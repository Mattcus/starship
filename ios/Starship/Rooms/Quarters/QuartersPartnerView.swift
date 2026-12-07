import SwiftUI

/// The Quarters' section for his wife: date nights (on a rhythm, with ideas that fit the next free evening and its
/// weather), things she mentions, break days for her, and her dates. Every tap is his own and works offline;
/// a booked date night or break day is a ghost block he confirms in Navigation.
struct QuartersPartnerView: View {
    @Environment(AppModel.self) var app
    let loader: ScreenLoader<QuartersScreen>
    let partner: QuartersPartner
    let dates: [KeyDateRecord]
    let catchup: [EveryChoice]
    @State private var editingHer: PersonRecord?
    @State private var idea: IdeaRecord?
    @State private var mention = ""

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            if let her = partner.person {
                dateNightCard(her)
                mentionsCard(her)
                breakCard(her)
                datesCard(her)
            } else {
                Card {
                    VStack(alignment: .leading, spacing: Theme.Space.s) {
                        SectionTitle(text: "Your wife")
                        QuartersUI.hint("Add her to plan date nights on a rhythm, keep the things she mentions for birthdays and holidays, and plan her a break day now and then.")
                        Button("Add her", systemImage: "heart") { editingHer = .blank(circle: "partner") }
                            .font(Theme.Font.bodyStrong).tint(Theme.Palette.accent)
                    }
                }
            }
        }
        .sheet(item: $editingHer) { row in
            PersonEditor(row: row, catchup: catchup, datenight: partner.datenight, breaks: partner.breaks, isNew: partner.person == nil,
                         save: saveHer, inTouch: { _ in }, remove: { removeHer($0) })
        }
        .sheet(item: $idea) { row in
            IdeaEditor(row: row, isNew: !partner.ideas.contains { $0.key == row.key }, save: saveIdea, remove: { removeIdea($0) })
        }
    }

    // MARK: Cards

    private func dateNightCard(_ her: PersonRecord) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                QuartersUI.header("Date night", add: "Add a date idea") { idea = .blank(for: "date") }
                Text(partner.dateWords ?? "").font(Theme.Font.caption)
                    .foregroundStyle(partner.dateDue == true ? Theme.Palette.accent : Theme.Palette.textSecondary)
                if let planned = partner.planned {
                    QuartersUI.line(symbol: "heart.fill", title: planned.title, detail: planned.when, lit: true)
                } else if let evening = partner.evening {
                    QuartersUI.line(symbol: evening.outdoor == false ? "cloud.rain" : "moon.stars",
                                    title: "\(evening.words) is free", detail: evening.weather, lit: false)
                    let picks = partner.picks ?? []
                    if picks.isEmpty {
                        QuartersUI.hint(partner.ideas.isEmpty ? "Add a few ideas (dinner out, a walk, a film) and the ship picks ones that suit the evening."
                                                               : "No idea suits that evening's weather. Book it anyway, or add an indoor one.")
                    }
                    ForEach(picks, id: \.key) { pick in
                        HStack(spacing: Theme.Space.s) {
                            Button { idea = pick } label: {
                                QuartersUI.line(symbol: Self.symbol(pick.setting), title: pick.text, detail: pick.costLabel, lit: false)
                            }
                            .buttonStyle(.plain)
                            Button { book(evening.date, pick) } label: { QuartersUI.pill("Book") }
                                .buttonStyle(.plain)
                                .accessibilityLabel("Book \(pick.text) for \(evening.words)")
                        }
                    }
                    Button("Book it without an idea") { book(evening.date, nil) }
                        .font(Theme.Font.caption).tint(Theme.Palette.accent)
                } else {
                    QuartersUI.hint("No free evening in the next ten days.")
                }
                Button("We had one tonight", systemImage: "checkmark.circle") { hadOne() }
                    .font(Theme.Font.caption).tint(Theme.Palette.accent)
                if !partner.ideas.isEmpty {
                    DisclosureGroup(partner.ideas.count == 1 ? "1 idea" : "All \(partner.ideas.count) ideas") {
                        ForEach(partner.ideas, id: \.key) { row in
                            Button { idea = row } label: {
                                QuartersUI.line(symbol: Self.symbol(row.setting), title: row.text, detail: row.costLabel, lit: false)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
                }
            }
        }
    }

    private func mentionsCard(_ her: PersonRecord) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                HStack {
                    SectionTitle(text: "Things she mentions")
                    Spacer()
                    Button("Edit \(her.name)", systemImage: "pencil") { editingHer = her }
                        .labelStyle(.iconOnly).tint(Theme.Palette.accent)
                }
                HStack {
                    TextField("She mentioned…", text: $mention).onSubmit(addMention)
                    Button("Keep it", systemImage: "plus.circle.fill", action: addMention)
                        .labelStyle(.iconOnly).tint(Theme.Palette.accent).disabled(!filled(mention))
                }
                ForEach(her.gifts, id: \.key) { gift in
                    Button { toggle(gift, of: her) } label: {
                        QuartersUI.line(symbol: gift.status == "idea" ? "gift" : "checkmark.circle.fill", title: gift.text,
                                        detail: gift.status == "idea" ? "" : "Got it", lit: false, done: gift.status != "idea")
                    }
                    .buttonStyle(.plain)
                }
                if her.gifts.isEmpty {
                    QuartersUI.hint("Kept for her birthday, your anniversary and the holidays: they show with each reminder.")
                }
            }
        }
    }

    private func breakCard(_ her: PersonRecord) -> some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                SectionTitle(text: "A break day for \(her.name)")
                Text(partner.breakWords ?? "").font(Theme.Font.caption)
                    .foregroundStyle(partner.breakDue == true ? Theme.Palette.accent : Theme.Palette.textSecondary)
                if partner.breakPlanned == nil {
                    Button("Plan one on the next free weekend day", systemImage: "sun.max") { planBreak() }
                        .font(Theme.Font.caption).tint(Theme.Palette.accent)
                }
                QuartersUI.hint("It goes into Navigation as a ghost block for you to confirm.")
            }
        }
    }

    private func datesCard(_ her: PersonRecord) -> some View {
        let hers = dates.filter { $0.person == her.key || $0.person == her.id.map(String.init) }
        return Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                SectionTitle(text: "Her dates")
                if hers.isEmpty {
                    QuartersUI.hint("Add her birthday by editing her, and your anniversary in People › Coming up.")
                }
                ForEach(hers, id: \.key) { row in
                    QuartersUI.line(symbol: QuartersPeopleView.symbol(row.kind), title: row.title,
                                    detail: [row.when, row.done ? "Sorted" : ""].filter { !$0.isEmpty }.joined(separator: " · "), lit: row.pressing)
                }
            }
        }
    }

    static func symbol(_ setting: String) -> String {
        switch setting {
        case "outdoor": "leaf"
        case "indoor": "house"
        default: "sparkles"
        }
    }

    // MARK: Actions

    private func change(_ edit: (inout QuartersPartner) -> Void) {
        loader.update { screen in
            guard var partner = screen.partner else { return }
            edit(&partner)
            screen.partner = partner
        }
    }

    private func saveHer(_ row: PersonRecord) {
        change { $0.person = row }
        Task { await app.saveQuarters("people", row); settle() }
    }

    private func removeHer(_ row: PersonRecord) {
        change { $0.person = nil }
        Task { await app.removeQuarters("people", row.key); settle() }
    }

    private func addMention() {
        let text = mention.trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty, var her = partner.person else { return }
        her.gifts.insert(.blank(text), at: 0)
        mention = ""
        saveHer(her)
    }

    private func toggle(_ gift: GiftRecord, of her: PersonRecord) {
        var her = her
        guard let index = her.gifts.firstIndex(where: { $0.key == gift.key }) else { return }
        her.gifts[index].status = gift.status == "idea" ? "bought" : "idea"
        saveHer(her)
    }

    private func book(_ day: String, _ pick: IdeaRecord?) {
        change { partner in
            partner.planned = GatheringRecord(id: nil, clientId: UUID().uuidString, title: pick.map { "Date night: \($0.text)" } ?? "Date night",
                                              on: day, atTime: "18:30", place: "", people: [], names: [], guests: [], notes: "",
                                              status: "planned", when: partner.evening?.words ?? "")
            partner.dateDue = false
        }
        loader.update { $0.pressing.removeAll { $0.kind == "datenight" } }
        Task { await app.bookDateNight(day: day, idea: pick?.key); settle() }
    }

    private func hadOne() {
        change { partner in
            partner.dateWords = "Last one today"
            partner.dateDue = false
            partner.planned = nil
        }
        loader.update { $0.pressing.removeAll { $0.kind == "datenight" } }
        Task { await app.bookDateNight(day: nil, idea: nil, done: true); settle() }
    }

    private func planBreak() {
        change { partner in
            partner.breakPlanned = QuartersDay.string(.now)
            partner.breakWords = "Planning it…"
            partner.breakDue = false
        }
        loader.update { $0.pressing.removeAll { $0.kind == "breakday" } }
        Task { await app.planBreakDay(); settle() }
    }

    private func saveIdea(_ row: IdeaRecord) {
        change { partner in
            if let index = partner.ideas.firstIndex(where: { $0.clientId == row.clientId || ($0.id != nil && $0.id == row.id) }) {
                partner.ideas[index] = row
            } else {
                partner.ideas.append(row)
            }
        }
        Task { await app.saveQuarters("ideas", row); settle() }
    }

    private func removeIdea(_ row: IdeaRecord) {
        change { partner in
            partner.ideas.removeAll { $0.key == row.key }
            partner.picks?.removeAll { $0.key == row.key }
        }
        Task { await app.removeQuarters("ideas", row.key); settle() }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

/// An idea on a list he keeps (date nights now, the kids' activities later): what, inside or out, and roughly what it costs.
struct IdeaEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: IdeaRecord
    let isNew: Bool
    let save: (IdeaRecord) -> Void
    let remove: (IdeaRecord) -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(row.forWhom == "kids" ? "Playground and a babyccino" : "Dinner at the new Thai place", text: $row.text)
                    Picker("Where", selection: $row.setting) {
                        Text("Inside").tag("indoor")
                        Text("Outside").tag("outdoor")
                        Text("Either").tag("either")
                    }
                    Picker("Cost", selection: $row.cost) {
                        Text("Free").tag(0)
                        Text("$").tag(1)
                        Text("$$").tag(2)
                        Text("$$$").tag(3)
                    }
                } footer: {
                    Text("Outside ideas wait for a dry, mild day.")
                }
                Section("Notes") {
                    TextField("Book ahead, closed Mondays", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New idea" : "Idea", canSave: filled(row.text)) {
                var out = row
                out.text = out.text.trimmingCharacters(in: .whitespaces)
                save(out)
            }
        }
    }
}
