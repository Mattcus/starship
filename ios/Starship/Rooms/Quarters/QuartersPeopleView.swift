import SwiftUI

/// The Quarters' people section: dates coming up, family, friends and get-togethers.
/// Marcus types everyone in himself; every tap is his own and works offline.
struct QuartersPeopleView: View {
    @Environment(AppModel.self) var app
    let loader: ScreenLoader<QuartersScreen>
    let people: QuartersPeople
    @State private var person: PersonRecord?
    @State private var keyDate: KeyDateRecord?
    @State private var gathering: GatheringRecord?

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            comingUpCard
            circleCard("family", title: "Family", hint: "Mum, Dad, brothers and sisters. Set how often you'd like to catch up, and add birthdays and gift ideas.")
            circleCard("friend", title: "Friends", hint: "The people you don't want to drift from. A gentle nudge when it's been a while.")
            gatheringsCard
        }
        .sheet(item: $person) { row in
            PersonEditor(row: row, catchup: people.catchup, isNew: !people.people.contains { $0.key == row.key },
                         save: savePerson, inTouch: { tick("people", $0.key) }, remove: { remove("people", $0.key) })
        }
        .sheet(item: $keyDate) { row in
            KeyDateEditor(row: row, people: people.people, isNew: !people.dates.contains { $0.key == row.key },
                          save: saveDate, remove: { remove("dates", $0.key) })
        }
        .sheet(item: $gathering) { row in
            GatheringEditor(row: row, people: people.people, isNew: !people.gatherings.contains { $0.key == row.key },
                            save: saveGathering, remove: { remove("gatherings", $0.key) })
        }
    }

    // MARK: Cards

    private var comingUp: [KeyDateRecord] { people.dates.filter { $0.daysAway <= 60 } }

    private var comingUpCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                QuartersUI.header("Coming up", add: "Add an anniversary or date") { keyDate = .blank() }
                if comingUp.isEmpty {
                    QuartersUI.hint(people.dates.isEmpty ? "Birthdays come from each person. Add anniversaries and other days here."
                                                         : "Nothing in the next two months.")
                }
                ForEach(comingUp, id: \.key) { row in
                    HStack(spacing: Theme.Space.s) {
                        Button { open(row) } label: {
                            QuartersUI.line(symbol: Self.symbol(row.kind), title: row.title,
                                            detail: [row.when, row.giftIdeas > 0 ? "\(row.giftIdeas) gift idea\(row.giftIdeas == 1 ? "" : "s")" : "",
                                                     row.done ? "Sorted" : ""].filter { !$0.isEmpty }.joined(separator: " · "),
                                            lit: row.pressing)
                        }
                        .buttonStyle(.plain)
                        if row.pressing {
                            Button { dateDone(row) } label: { QuartersUI.pill("Sorted") }
                                .buttonStyle(.plain)
                                .accessibilityLabel("Sorted for this year: \(row.title)")
                        }
                    }
                }
                let later = people.dates.count - comingUp.count
                if later > 0 {
                    QuartersUI.hint("\(later) more later in the year")
                }
            }
        }
    }

    private func circleCard(_ circle: String, title: String, hint: String) -> some View {
        let rows = people.people.filter { $0.circle == circle }
        return Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                QuartersUI.header(title, add: circle == "family" ? "Add family" : "Add a friend") { person = .blank(circle: circle) }
                if rows.isEmpty { QuartersUI.hint(hint) }
                ForEach(rows, id: \.key) { row in
                    HStack(spacing: Theme.Space.s) {
                        Button { person = row } label: {
                            QuartersUI.line(symbol: "person.fill", title: row.name, detail: Self.personDetail(row), lit: row.catchupDue)
                        }
                        .buttonStyle(.plain)
                        .contextMenu {
                            Button("In touch today", systemImage: "hand.wave") { tick("people", row.key) }
                        }
                        if row.catchupDue {
                            Button { tick("people", row.key) } label: { QuartersUI.pill("In touch") }
                                .buttonStyle(.plain)
                                .accessibilityLabel("In touch today with \(row.name)")
                        }
                    }
                }
            }
        }
    }

    private var gatheringsCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                QuartersUI.header("Get-togethers", add: "Plan or log a get-together") { gathering = .blank() }
                if people.gatherings.isEmpty {
                    QuartersUI.hint("Family dinners and catch-ups: plan one with who's coming and what they're bringing, or log one that happened.")
                }
                ForEach(people.gatherings, id: \.key) { row in
                    let ready = row.status == "planned" && (row.on.map { $0 <= QuartersDay.string(.now) } ?? false)
                    HStack(spacing: Theme.Space.s) {
                        Button { gathering = row } label: {
                            QuartersUI.line(symbol: row.status == "done" ? "checkmark.circle" : "fork.knife", title: row.title,
                                            detail: [row.when, row.names.joined(separator: ", ")].filter { !$0.isEmpty }.joined(separator: " · "),
                                            lit: row.status == "planned", done: false)
                        }
                        .buttonStyle(.plain)
                        if ready {
                            Button { gatheringDone(row) } label: { QuartersUI.pill("It happened") }
                                .buttonStyle(.plain)
                        }
                    }
                }
            }
        }
    }

    static func symbol(_ kind: String) -> String {
        switch kind {
        case "birthday": "gift.fill"
        case "anniversary": "heart.fill"
        default: "calendar"
        }
    }

    static func personDetail(_ row: PersonRecord) -> String {
        var bits = [row.relationship, row.inTouch]
        if row.catchupDays > 0 { bits.append(row.catchup) }
        if let birthday = row.birthday {
            bits.append("Birthday \(birthday.day) \(Calendar.current.shortMonthSymbols[birthday.month - 1])")
        }
        return bits.filter { !$0.isEmpty }.joined(separator: " · ")
    }

    // MARK: Actions

    private func open(_ row: KeyDateRecord) {
        if row.kind == "birthday", let who = people.people.first(where: { row.person == String($0.id ?? -1) || row.person == $0.clientId }) {
            person = who
        } else {
            keyDate = row
        }
    }

    private func change(_ edit: (inout QuartersPeople) -> Void) {
        loader.update { screen in
            guard var people = screen.people else { return }
            edit(&people)
            screen.people = people
        }
    }

    private func savePerson(_ row: PersonRecord) {
        change { QuartersPeopleView.upsert(&$0.people, row) }
        Task { await app.saveQuarters("people", row); settle() }
    }

    private func saveDate(_ row: KeyDateRecord) {
        change { QuartersPeopleView.upsert(&$0.dates, row) }
        Task { await app.saveQuarters("dates", row); settle() }
    }

    private func saveGathering(_ row: GatheringRecord) {
        change { QuartersPeopleView.upsert(&$0.gatherings, row) }
        Task { await app.saveQuarters("gatherings", row); settle() }
    }

    private func tick(_ kind: String, _ key: String) {
        change { people in
            if let index = people.people.firstIndex(where: { $0.key == key }) {
                people.people[index].lastInTouch = QuartersDay.string(.now)
                people.people[index].inTouch = "In touch today"
                people.people[index].catchupDue = false
            }
        }
        loader.update { $0.pressing.removeAll { $0.section == "people" && $0.kind == "catchup" && String($0.id) == key } }
        Task { await app.quartersTick(kind, key); settle() }
    }

    private func dateDone(_ row: KeyDateRecord) {
        change { people in
            if let index = people.dates.firstIndex(where: { $0.key == row.key }) { people.dates[index].done = true }
        }
        loader.update { $0.pressing.removeAll { $0.key == "keydate-\(row.id ?? -1)" } }
        Task { await app.quartersTick("dates", row.key); settle() }
    }

    private func gatheringDone(_ row: GatheringRecord) {
        change { people in
            if let index = people.gatherings.firstIndex(where: { $0.key == row.key }) { people.gatherings[index].status = "done" }
        }
        loader.update { $0.pressing.removeAll { $0.key == "gathering-\(row.id ?? -1)" } }
        Task { await app.quartersTick("gatherings", row.key); settle() }
    }

    private func remove(_ kind: String, _ key: String) {
        change { people in
            people.people.removeAll { kind == "people" && $0.key == key }
            people.dates.removeAll { kind == "dates" && $0.key == key }
            people.gatherings.removeAll { kind == "gatherings" && $0.key == key }
        }
        Task { await app.removeQuarters(kind, key); settle() }
    }

    static func upsert<Row: HasClientId>(_ rows: inout [Row], _ row: Row) {
        if let index = rows.firstIndex(where: { $0.clientId == row.clientId || ($0.rowId != nil && $0.rowId == row.rowId) }) {
            rows[index] = row
        } else {
            rows.append(row)
        }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

extension PersonRecord: HasClientId { var rowId: Int? { id } }
extension KeyDateRecord: HasClientId { var rowId: Int? { id } }
extension GatheringRecord: HasClientId { var rowId: Int? { id } }

/// Small shared pieces for the Quarters' cards.
enum QuartersUI {
    static func header(_ title: String, add label: String, _ action: @escaping () -> Void) -> some View {
        HStack {
            SectionTitle(text: title)
            Spacer()
            Button("Add", systemImage: "plus", action: action)
                .font(Theme.Font.caption).tint(Theme.Palette.accent)
                .accessibilityLabel(label)
        }
    }

    static func hint(_ text: String) -> some View {
        Text(text).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
    }

    static func line(symbol: String, title: String, detail: String, lit: Bool, done: Bool = false) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: symbol)
                .foregroundStyle(lit ? Theme.Palette.accent : Theme.Palette.textSecondary)
                .frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(Theme.Font.bodyStrong)
                    .foregroundStyle(done ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                    .strikethrough(done)
                    .multilineTextAlignment(.leading)
                if !detail.isEmpty {
                    Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                }
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }

    static func pill(_ title: String) -> some View {
        Text(title)
            .font(Theme.Font.caption)
            .padding(.horizontal, 10).padding(.vertical, 6)
            .foregroundStyle(Theme.Palette.background)
            .background(Theme.Palette.accent, in: Capsule())
    }
}
