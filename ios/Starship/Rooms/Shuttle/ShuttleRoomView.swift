import SwiftUI

/// The Shuttle: Marcus's opportunities by stage, from Found to Won. Opens from cache, and every move works offline.
struct ShuttleRoomView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<ShuttleBoard>(key: "shuttle", path: "api/v2/shuttle")
    @State private var scout = ScreenLoader<ScoutDigest>(key: "scout", path: "api/v2/scout")
    @State private var stage: String?
    @State private var adding = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let digest = scout.value {
                    ScoutCard(digest: digest, chosen: { crew in
                        withAnimation(.snappy) { scout.update { $0.scout = crew } }
                        Task { await scout.refresh(using: app) }
                    }, stoodDown: {
                        withAnimation(.snappy) { scout.update { $0.scout = nil } }
                    })
                }
                if let board = loader.value {
                    content(board)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .refreshable {
            async let board: Void = loader.refresh(using: app)
            async let picks: Void = scout.refresh(using: app)
            _ = await (board, picks)
        }
        .navigationTitle("Shuttle")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            NavigationLink(value: ContactRoute.list) { Label("Contacts", systemImage: "person.2") }
            NavigationLink(value: BioRoute.value) { Label("Bio library", systemImage: "text.book.closed") }
            Button("Add", systemImage: "plus") { adding = true }
        }
        .sheet(isPresented: $adding) {
            AddOpportunitySheet { new in
                loader.update { $0 = $0.adding(new, localId: AppModel.localId()) }
                stage = "shortlisted"
                Task { await app.addOpportunity(new); await settle() }
            }
        }
        .task {
            async let board: Void = loader.load(using: app)
            async let picks: Void = scout.load(using: app)
            _ = await (board, picks)
        }
    }

    private func settle() async {
        if app.pendingWrites == 0 {
            await loader.refresh(using: app)
            await scout.refresh(using: app)
        }
    }

    /// The stage on show: Marcus's pick, else the first open stage with anything in it.
    private func shown(_ board: ShuttleBoard) -> String {
        if let stage { return stage }
        return board.stages.first { $0.open && $0.count > 0 }?.key ?? "shortlisted"
    }

    @ViewBuilder private func content(_ board: ShuttleBoard) -> some View {
        let current = shown(board)
        if !board.followUps.isEmpty { followUpCard(board) }
        stageChips(board, current: current)
        if let column = board.stages.first(where: { $0.key == current }) {
            Card {
                HStack {
                    SectionTitle(text: column.label)
                    Spacer()
                    if !column.open, column.count > column.items.count {
                        Text("Latest \(column.items.count) of \(column.count)").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    }
                }
                if column.items.isEmpty {
                    Text(Self.empty(column.key)).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                }
                ForEach(Array(column.items.enumerated()), id: \.element.id) { index, card in
                    if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                    OpportunityRow(card: card)
                }
            }
        }
        if let results = board.results, let decided = results.decided, decided > 0 {
            Text("Won \(results.won ?? 0) of \(decided) with a result" + (results.waiting.map { $0 > 0 ? " · \($0) waiting to hear" : "" } ?? ""))
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                .frame(maxWidth: .infinity)
        }
    }

    private func followUpCard(_ board: ShuttleBoard) -> some View {
        let due = board.stages.flatMap(\.items).filter { board.followUps.contains($0.id) }
        return Card(tint: Theme.Palette.surfaceRaised) {
            Label(due.count == 1 ? "1 to follow up" : "\(due.count) to follow up", systemImage: "arrow.uturn.forward")
                .font(Theme.Font.heading).foregroundStyle(Theme.Palette.warning)
            ForEach(due) { card in
                NavigationLink(value: OpportunityRoute.value(card.id)) {
                    HStack {
                        Text(card.title).font(Theme.Font.bodyStrong).lineLimit(2)
                        Spacer()
                        if let days = card.daysWaiting { Text("\(days) days").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
    }

    private func stageChips(_ board: ShuttleBoard, current: String) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: Theme.Space.s) {
                ForEach(board.stages) { column in
                    let chosen = column.key == current
                    Button {
                        withAnimation(.snappy) { stage = column.key }
                    } label: {
                        HStack(spacing: 5) {
                            Image(systemName: Pipeline.symbol(column.key)).font(.system(size: 12, weight: .bold))
                            Text(column.label)
                            Text("\(column.count)").foregroundStyle(chosen ? Theme.Palette.background.opacity(0.7) : Theme.Palette.textFaint)
                        }
                        .font(Theme.Font.caption)
                        .padding(.horizontal, 12).padding(.vertical, 8)
                        .foregroundStyle(chosen ? Theme.Palette.background : Theme.Palette.textPrimary)
                        .background(chosen ? Theme.Palette.accent : Theme.Palette.surface.opacity(column.open ? 1 : 0.6), in: Capsule())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(column.label), \(column.count)")
                    .accessibilityAddTraits(chosen ? .isSelected : [])
                }
            }
        }
    }

    static func empty(_ stage: String) -> String {
        switch stage {
        case "found": "Nothing new found. Sources are checked through the day."
        case "shortlisted": "Nothing shortlisted. Add one with + or shortlist from Found."
        case "drafting": "Nothing being drafted."
        case "sent": "Nothing waiting to hear back."
        case "follow_up": "Nothing to chase."
        case "won": "No wins recorded yet."
        default: "Nothing here."
        }
    }
}

/// One opportunity on the board: what, who, when, and how well it fits.
struct OpportunityRow: View {
    let card: PipelineCard

    var body: some View {
        let row = HStack(alignment: .top, spacing: Theme.Space.s) {
            VStack(alignment: .leading, spacing: 3) {
                Text(card.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    .multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                if let line = subtitle { Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1) }
                HStack(spacing: Theme.Space.s) {
                    if let date = card.dates?.first {
                        Label(Pipeline.when(date), systemImage: "calendar").foregroundStyle(urgent(date) ? Theme.Palette.warning : Theme.Palette.textSecondary)
                    }
                    if let cents = card.outcomeValueCents { Label(Pipeline.money(cents), systemImage: "dollarsign.circle.fill").foregroundStyle(Theme.Palette.success) }
                    if card.followUpDue == true { Label("Follow up", systemImage: "arrow.uturn.forward").foregroundStyle(Theme.Palette.warning) }
                }
                .font(Theme.Font.caption)
            }
            Spacer(minLength: 0)
            if let fit = card.fit { FitDial(fit: fit) }
        }
        .contentShape(Rectangle())

        if card.id > 0 {
            NavigationLink(value: OpportunityRoute.value(card.id)) { row }.buttonStyle(.plain)
        } else {
            row.opacity(0.6).accessibilityHint("Waiting to reach the ship")
        }
    }

    private var subtitle: String? {
        let bits = [card.organisation, card.type].compactMap { $0 }.filter { !$0.isEmpty }
        return bits.isEmpty ? nil : bits.joined(separator: " · ")
    }

    private func urgent(_ date: OpportunityDate) -> Bool {
        date.label == "Closes" && (date.days ?? 99) <= 7
    }
}

/// How well it fits Marcus's goals, out of 100.
struct FitDial: View {
    let fit: Int
    var body: some View {
        ZStack {
            Circle().stroke(Theme.Palette.track, lineWidth: 4)
            Circle().trim(from: 0, to: CGFloat(min(max(fit, 0), 100)) / 100)
                .stroke(fit >= 70 ? Theme.Palette.success : fit >= 50 ? Theme.Palette.accent : Theme.Palette.textFaint,
                        style: StrokeStyle(lineWidth: 4, lineCap: .round))
                .rotationEffect(.degrees(-90))
            Text("\(fit)").font(Theme.Font.gauge).foregroundStyle(Theme.Palette.textPrimary)
        }
        .frame(width: 38, height: 38)
        .accessibilityElement()
        .accessibilityLabel("Fit \(fit) out of 100")
    }
}

/// Add an opportunity by hand, or fill it in from a link when the ship can read it.
struct AddOpportunitySheet: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    var save: (NewOpportunity) -> Void
    @State private var draft = NewOpportunity()
    @State private var hasDeadline = false
    @State private var deadline = Date.now.addingTimeInterval(14 * 86_400)
    @State private var reading = false
    @State private var readNote: String?

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Link (optional)", text: $draft.sourceUrl)
                        .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                    Button {
                        fillIn()
                    } label: {
                        if reading { HStack { ProgressView(); Text("Reading the link…") } } else { Label("Fill in from the link", systemImage: "wand.and.stars") }
                    }
                    .disabled(!canRead)
                    .opacity(canRead || reading ? 1 : 0.4)
                } footer: {
                    Text(readNote ?? (app.isOffline ? "Filling in from a link needs the ship. You can still add it yourself." : "Uses the crew's AI, within its monthly cap. Check what it fills in."))
                }
                Section {
                    TextField("Title", text: $draft.title)
                    TextField("Who it's with", text: $draft.organisation)
                    Picker("Kind", selection: $draft.opportunityType) {
                        ForEach(Pipeline.kinds, id: \.key) { Text($0.label).tag($0.key) }
                    }
                    Toggle("Closing date", isOn: $hasDeadline.animation())
                    if hasDeadline { DatePicker("Closes", selection: $deadline, displayedComponents: .date) }
                }
                Section("Notes") {
                    TextField("What it is, what it asks for", text: $draft.description, axis: .vertical).lineLimit(2...6)
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Add opportunity")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Add") {
                        var new = draft
                        new.title = new.title.trimmingCharacters(in: .whitespacesAndNewlines)
                        new.deadline = hasDeadline ? NavCalendar.key(deadline) : nil
                        save(new)
                        dismiss()
                    }
                    .disabled(draft.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
        .presentationDetents([.large])
    }

    private var canRead: Bool {
        !reading && draft.sourceUrl.trimmingCharacters(in: .whitespaces).count >= 8 && !app.isOffline
    }

    private func fillIn() {
        reading = true
        readNote = nil
        Task {
            defer { reading = false }
            do {
                let found = try await app.extractOpportunity(from: draft.sourceUrl.trimmingCharacters(in: .whitespaces))
                if let title = found.title, !title.isEmpty { draft.title = title }
                if let text = found.description, !text.isEmpty { draft.description = text }
                if let kind = found.opportunityType, Pipeline.kinds.contains(where: { $0.key == kind }) { draft.opportunityType = kind }
                if let day = found.deadline.flatMap(NavCalendar.date) { deadline = day; hasDeadline = true }
                readNote = "Filled in from the link. Check it before adding."
            } catch let error as APIError {
                readNote = error.message
            } catch {
                readNote = "Couldn't read that link. Fill in the details yourself."
            }
        }
    }
}
