import SwiftUI

/// Pushed onto the navigation stack as "opportunity:<id>".
enum OpportunityRoute {
    static func value(_ id: Int) -> String { "opportunity:\(id)" }
    static func id(from value: String) -> Int? { value.hasPrefix("opportunity:") ? Int(value.dropFirst(12)) : nil }
}

/// One opportunity in full, with the next step a tap away. Every move shows at once and is queued for the ship.
struct OpportunityDetailView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.openURL) private var openURL
    let id: Int
    @State private var loader: ScreenLoader<OpportunityDetail>
    @State private var winning = false
    @State private var losing = false
    @State private var parking = false
    @State private var choosingContact = false
    @State private var writing: DraftKind?
    @State private var rewriting: DraftKind?
    @State private var editingDraft: DraftEdit?
    @State private var draftNote: String?

    init(id: Int) {
        self.id = id
        _loader = State(initialValue: ScreenLoader(key: "opportunity.\(id)", path: "api/v2/shuttle/opportunities/\(id)"))
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let item = loader.value {
                    content(item)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .refreshable { await loader.refresh(using: app) }
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle(loader.value.map { Pipeline.label($0.phoneStage) } ?? "Opportunity")
        .toolbarTitleDisplayMode(.inline)
        .toolbar { if let item = loader.value { moveMenu(item) } }
        .sheet(isPresented: $winning) {
            WonSheet { cents, note in record("won", stage: "won", cents: cents, note: note) }.presentationDetents([.medium])
        }
        .sheet(isPresented: $parking) {
            ParkSheet { day, reason in park(until: day, reason: reason) }.presentationDetents([.medium])
        }
        .sheet(isPresented: $choosingContact) {
            ContactChooser(current: loader.value?.contact?.id) { row in linkContact(row) }
        }
        .sheet(item: $editingDraft) { edit in
            DraftEditor(edit: edit) { text in saveDraft(edit.kind, text) }
        }
        .confirmationDialog("Replace your draft?", isPresented: Binding(get: { rewriting != nil }, set: { if !$0 { rewriting = nil } }),
                            titleVisibility: .visible, presenting: rewriting) { kind in
            Button("Write a new \(kind.label.lowercased())", role: .destructive) { write(kind) }
        } message: { _ in
            Text("The crew writes a fresh one from your bio library. Your current draft and edits are replaced.")
        }
        .confirmationDialog("How did it go?", isPresented: $losing, titleVisibility: .visible) {
            ForEach(Pipeline.lostReasons, id: \.key) { reason in
                Button(reason.label) { record(reason.key, stage: "lost") }
            }
        }
        .task { await loader.load(using: app) }
    }

    // MARK: Sections

    @ViewBuilder private func content(_ item: OpportunityDetail) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 4) {
                    Label(Pipeline.label(item.phoneStage), systemImage: Pipeline.symbol(item.phoneStage))
                        .font(Theme.Font.badge).foregroundStyle(Theme.Palette.accent)
                    Text(item.title).font(Theme.Font.title).fixedSize(horizontal: false, vertical: true)
                    let who = [item.organisation, item.type].compactMap { $0 }.filter { !$0.isEmpty }
                    if !who.isEmpty { Text(who.joined(separator: " · ")).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                }
                Spacer(minLength: 0)
                if let fit = item.fit { FitDial(fit: fit) }
            }
            facts(item)
        }
        actions(item)
        if let why = nonEmpty(item.whyFull ?? item.why) { textCard("Why it fits", why) }
        if let next = nonEmpty(item.nextAction) { textCard("Next step", next) }
        if let what = nonEmpty(item.description) { textCard("What it is", what) }
        if let toDo = item.toDo, !toDo.isEmpty, Pipeline.openStages.contains(item.phoneStage) {
            Card {
                SectionTitle(text: item.toDoIsGuess == true ? "Usually needed" : "To do")
                ForEach(toDo, id: \.title) { row in
                    Label(row.title, systemImage: row.status == "ready" ? "checkmark.circle.fill" : "circle")
                        .font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                }
            }
        }
        if Pipeline.openStages.contains(item.phoneStage) || DraftKind.allCases.contains(where: { $0.text(in: item) != nil }) {
            drafts(item)
        }
        if let note = nonEmpty(item.outcomeNote) { textCard("Note", note) }
        if let notes = nonEmpty(item.notes) { textCard("Notes", notes) }
    }

    @ViewBuilder private func facts(_ item: OpportunityDetail) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(item.dates ?? [], id: \.label) { date in
                Label(Pipeline.when(date), systemImage: "calendar")
            }
            if let days = item.daysWaiting {
                Label(item.followUpDue == true ? "No reply for \(days) days: time to follow up"
                        : days == 0 ? "Sent today" : "Waiting \(days) day\(days == 1 ? "" : "s")",
                      systemImage: "hourglass")
                    .foregroundStyle(item.followUpDue == true ? Theme.Palette.warning : Theme.Palette.textSecondary)
            }
            if let cents = item.outcomeValueCents { Label("Won \(Pipeline.money(cents))", systemImage: "trophy.fill").foregroundStyle(Theme.Palette.success) }
            if let money = nonEmpty(item.money) { Label(money, systemImage: "dollarsign.circle") }
            if let place = nonEmpty(item.where) { Label(place, systemImage: "mappin.and.ellipse") }
            if let time = item.time, let line = Self.timeLine(time) { Label(line, systemImage: "clock") }
            if let contact = item.contact {
                HStack {
                    NavigationLink(value: ContactRoute.value(contact.id)) {
                        Label([contact.name, contact.organisation].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "),
                              systemImage: "person.crop.circle")
                    }
                    Button("Change") { choosingContact = true }.foregroundStyle(Theme.Palette.accent)
                }
            } else {
                Button { choosingContact = true } label: { Label("Who's it with?", systemImage: "person.crop.circle.badge.plus") }
                    .foregroundStyle(Theme.Palette.accent)
            }
            if let quest = item.quest {
                NavigationLink(value: ProjectRoute.value(for: quest.id)) { Label(quest.title, systemImage: "flag.fill") }
            }
            if let link = nonEmpty(item.sourceUrl), let url = URL(string: link), url.scheme?.hasPrefix("http") == true {
                Button { openURL(url) } label: { Label("Open the listing", systemImage: "safari") }
            }
        }
        .font(Theme.Font.caption)
        .foregroundStyle(Theme.Palette.textSecondary)
        .buttonStyle(.plain)
    }

    /// The obvious next step as a big button, then the rest.
    @ViewBuilder private func actions(_ item: OpportunityDetail) -> some View {
        let stage = item.phoneStage
        VStack(spacing: Theme.Space.s) {
            if Pipeline.openStages.contains(stage) {
                if let next = Pipeline.next(after: stage) {
                    bigButton(next.title, Pipeline.symbol(next.to), prominent: true) { move(to: next.to) }
                }
                if stage == "sent" || stage == "follow_up" {
                    HStack(spacing: Theme.Space.s) {
                        bigButton("Won", "trophy.fill") { winning = true }
                        bigButton("Didn't happen", "xmark") { losing = true }
                    }
                    if stage == "follow_up" {
                        bigButton("Followed up again", "arrow.uturn.forward") { move(to: "follow_up") }
                    }
                }
                bigButton(stage == "found" ? "Not this time" : "Park it", "pause.circle") { parking = true }
            } else {
                bigButton("Bring it back", "arrow.uturn.backward", prominent: true) { reopen() }
            }
        }
    }

    private func moveMenu(_ item: OpportunityDetail) -> some View {
        Menu {
            ForEach(Pipeline.openStages, id: \.self) { stage in
                Button { move(to: stage) } label: { Label(Pipeline.label(stage), systemImage: Pipeline.symbol(stage)) }
                    .disabled(stage == item.phoneStage)
            }
        } label: {
            Label("Move to", systemImage: "arrow.left.arrow.right")
        }
    }

    private func bigButton(_ title: String, _ symbol: String, prominent: Bool = false, action: @escaping () -> Void) -> some View {
        Button {
            UIImpactFeedbackGenerator(style: .light).impactOccurred()
            action()
        } label: {
            Label(title, systemImage: symbol)
                .font(Theme.Font.bodyStrong)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 12)
                .foregroundStyle(prominent ? Theme.Palette.background : Theme.Palette.textPrimary)
                .background(prominent ? Theme.Palette.accent : Theme.Palette.surfaceRaised,
                            in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
        }
        .buttonStyle(.plain)
    }

    private func textCard(_ title: String, _ text: String) -> some View {
        Card {
            SectionTitle(text: title)
            FoldingText(text: text)
        }
    }

    /// Pitch and cover letter: written by the crew from the bio library, or by Marcus. Never sent by the app.
    private func drafts(_ item: OpportunityDetail) -> some View {
        Card {
            SectionTitle(text: "Drafts")
            ForEach(Array(DraftKind.allCases.enumerated()), id: \.element) { index, kind in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                if let text = kind.text(in: item) {
                    draftRow(kind, text)
                } else {
                    emptyDraft(kind)
                }
            }
            if let draftNote {
                Text(draftNote).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
            HStack(spacing: 4) {
                Text("Drafts only. Nothing is sent for you.")
                Spacer()
                NavigationLink(value: BioRoute.value) { Text("Bio library") }.foregroundStyle(Theme.Palette.accent)
            }
            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }

    private func draftRow(_ kind: DraftKind, _ text: String) -> some View {
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            Text(kind.label).font(Theme.Font.bodyStrong)
            Button { editingDraft = DraftEdit(kind: kind, text: text) } label: {
                Text(text).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).multilineTextAlignment(.leading)
                    .lineLimit(8).fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            if writing == kind {
                Self.busy("The crew is writing…")
            } else {
                HStack(spacing: Theme.Space.m) {
                    Button("Edit", systemImage: "pencil") { editingDraft = DraftEdit(kind: kind, text: text) }
                    Button("Copy", systemImage: "doc.on.doc") {
                        UIPasteboard.general.string = text
                        UINotificationFeedbackGenerator().notificationOccurred(.success)
                    }
                    ShareLink(item: text) { Label("Share", systemImage: "square.and.arrow.up") }
                    Spacer()
                    Button("Rewrite", systemImage: "sparkles") { rewriting = kind }
                        .disabled(!canWrite).opacity(canWrite ? 1 : 0.4)
                }
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain).labelStyle(.titleAndIcon)
            }
        }
    }

    private func emptyDraft(_ kind: DraftKind) -> some View {
        HStack(spacing: Theme.Space.m) {
            if writing == kind {
                Self.busy("Writing a \(kind.label.lowercased())… this can take a minute")
            } else {
                Button(kind.write, systemImage: "sparkles") { write(kind) }
                    .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.accent)
                    .disabled(!canWrite).opacity(canWrite ? 1 : 0.4)
                Spacer()
                Button("Write it myself") { editingDraft = DraftEdit(kind: kind, text: "") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
        .buttonStyle(.plain)
    }

    private static func busy(_ words: String) -> some View {
        HStack(spacing: Theme.Space.s) {
            ProgressView().tint(Theme.Palette.accent)
            Text(words).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
    }

    private var canWrite: Bool { writing == nil && !app.isOffline && id > 0 }

    private func nonEmpty(_ text: String?) -> String? {
        guard let text = text?.trimmingCharacters(in: .whitespacesAndNewlines), !text.isEmpty else { return nil }
        return text
    }

    static func timeLine(_ time: TimeCheck) -> String? {
        guard let needed = time.needed, let free = time.free else { return nil }
        let hours = { (value: Double) in value.formatted(.number.precision(.fractionLength(0...1))) }
        switch time.verdict {
        case "fits": return "Needs about \(hours(needed)) h; you have \(hours(free)) h free before it closes"
        case "tight": return "Tight: about \(hours(needed)) h needed, \(hours(free)) h free"
        case "no": return "Probably won't fit: \(hours(needed)) h needed, \(hours(free)) h free"
        default: return nil
        }
    }

    // MARK: Changes: shown at once, queued for the ship

    private func show(_ change: (inout OpportunityDetail) -> Void) {
        withAnimation(.snappy) { loader.update(change) }
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func move(to stage: String) {
        show { item in
            item.phoneStage = stage
            item.followUpDue = false
            item.daysWaiting = (stage == "sent" || stage == "follow_up") ? 0 : nil
        }
        Task { await app.moveOpportunity(id, to: stage); await settle() }
    }

    private func record(_ outcome: String, stage: String, cents: Int? = nil, note: String = "") {
        UINotificationFeedbackGenerator().notificationOccurred(outcome == "won" ? .success : .warning)
        show { item in
            item.phoneStage = stage
            item.outcomeValueCents = cents
            item.daysWaiting = nil
        }
        Task { await app.opportunityOutcome(id, outcome, valueCents: cents, note: note); await settle() }
    }

    private func park(until day: Date?, reason: String) {
        show { item in
            item.phoneStage = "parked"
            item.revisitOn = day.map(NavCalendar.key)
            item.daysWaiting = nil
        }
        Task { await app.parkOpportunity(id, until: day.map(NavCalendar.key), reason: reason); await settle() }
    }

    private func linkContact(_ row: ContactRow?) {
        show { item in
            item.contact = row.map { LinkedContact(id: $0.id, name: $0.name, organisation: $0.organisation) }
            if let organisation = row?.organisation, !organisation.isEmpty, (item.organisation ?? "").isEmpty { item.organisation = organisation }
        }
        Task { await app.linkContact(row?.id, to: id); await settle() }
    }

    private func write(_ kind: DraftKind) {
        writing = kind
        draftNote = nil
        Task {
            defer { writing = nil }
            do {
                let fresh = try await app.writeDraft(id, kind: kind)
                UINotificationFeedbackGenerator().notificationOccurred(.success)
                show { $0 = fresh }
            } catch let error as APIError {
                draftNote = error.message
            } catch {
                draftNote = "The crew couldn't write this right now. Try again later, or write it yourself."
            }
        }
    }

    private func saveDraft(_ kind: DraftKind, _ text: String) {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        show { item in
            kind.set(clean, in: &item)
            if !clean.isEmpty, ["found", "shortlisted"].contains(item.phoneStage) { item.phoneStage = "drafting" }
        }
        Task { await app.saveDraft(id, kind: kind, text: clean); await settle() }
    }

    private func reopen() {
        show { $0.phoneStage = "shortlisted"; $0.outcomeValueCents = nil }
        Task { await app.reopenOpportunity(id); await settle() }
    }
}

/// "Won": what it paid, if Marcus knows yet.
private struct WonSheet: View {
    @Environment(\.dismiss) private var dismiss
    var save: (Int?, String) -> Void
    @State private var amount = ""
    @State private var note = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Amount in dollars (optional)", text: $amount).keyboardType(.decimalPad)
                    TextField("Note (optional)", text: $note)
                } footer: {
                    Text("The amount counts towards your results. Income itself is logged in the Vault.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Won it!")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        let dollars = Double(amount.replacingOccurrences(of: ",", with: "").replacingOccurrences(of: "$", with: ""))
                        save(dollars.map { Int(($0 * 100).rounded()) }, note)
                        dismiss()
                    }
                }
            }
        }
    }
}

/// Set it aside, with an optional day to look again (it comes back to Found then).
private struct ParkSheet: View {
    @Environment(\.dismiss) private var dismiss
    var save: (Date?, String) -> Void
    @State private var comeBack = true
    @State private var day = Calendar.current.date(byAdding: .month, value: 3, to: .now) ?? .now
    @State private var reason = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Toggle("Look again later", isOn: $comeBack.animation())
                    if comeBack { DatePicker("On", selection: $day, in: Date.now..., displayedComponents: .date) }
                    TextField("Why (optional)", text: $reason)
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Park it")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Park") { save(comeBack ? day : nil, reason); dismiss() }
                }
            }
        }
    }
}

/// Long text folded to a few lines, with "More" to open it.
private struct FoldingText: View {
    let text: String
    @State private var open = false

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            Text(text).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).textSelection(.enabled)
                .lineLimit(open ? nil : 5).fixedSize(horizontal: false, vertical: true)
            if text.count > 260 {
                Button(open ? "Less" : "More") { withAnimation(.snappy) { open.toggle() } }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
        }
    }
}

/// A draft being edited.
struct DraftEdit: Identifiable {
    let kind: DraftKind
    var text: String
    var id: String { kind.rawValue }
}

/// Edit a pitch or cover letter in full. Saved on the ship; nothing is sent.
private struct DraftEditor: View {
    @Environment(\.dismiss) private var dismiss
    let edit: DraftEdit
    var save: (String) -> Void
    @State private var text = ""
    @FocusState private var typing: Bool

    var body: some View {
        NavigationStack {
            TextEditor(text: $text)
                .font(Theme.Font.body)
                .focused($typing)
                .scrollContentBackground(.hidden)
                .overlay(alignment: .topLeading) {
                    if text.isEmpty {
                        Text("Write your \(edit.kind.label.lowercased()) here. It stays a draft; you send it yourself.")
                            .font(Theme.Font.body).foregroundStyle(Theme.Palette.textFaint)
                            .padding(.top, 8).padding(.leading, 5).allowsHitTesting(false)
                    }
                }
                .padding(Theme.Space.m)
                .background(Theme.Palette.background)
                .navigationTitle(edit.kind.label)
                .toolbarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Save") { save(text); dismiss() }.disabled(text == edit.text)
                    }
                }
                .onAppear { text = edit.text; typing = edit.text.isEmpty }
        }
    }
}
