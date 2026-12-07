import SwiftUI

/// Someone in the family or a friend: how often to catch up, their birthday and gift ideas, all in one save.
struct PersonEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: PersonRecord
    let catchup: [EveryChoice]
    var datenight: [EveryChoice] = []  // his wife only
    var breaks: [EveryChoice] = []
    let isNew: Bool
    let save: (PersonRecord) -> Void
    let inTouch: (PersonRecord) -> Void
    let remove: (PersonRecord) -> Void
    @State private var hasBirthday: Bool
    @State private var birthday: Date
    @State private var knowYear: Bool
    @State private var newGift = ""

    init(row: PersonRecord, catchup: [EveryChoice], datenight: [EveryChoice] = [], breaks: [EveryChoice] = [], isNew: Bool,
         save: @escaping (PersonRecord) -> Void, inTouch: @escaping (PersonRecord) -> Void, remove: @escaping (PersonRecord) -> Void) {
        _row = State(initialValue: row)
        self.catchup = catchup
        self.datenight = datenight
        self.breaks = breaks
        self.isNew = isNew
        self.save = save
        self.inTouch = inTouch
        self.remove = remove
        _hasBirthday = State(initialValue: row.birthday != nil)
        _knowYear = State(initialValue: row.birthday?.year != nil)
        let parts = DateComponents(year: row.birthday?.year ?? 1990, month: row.birthday?.month ?? 1, day: row.birthday?.day ?? 1)
        _birthday = State(initialValue: QuartersDay.calendar.date(from: parts) ?? .now)
    }

    private var choices: [EveryChoice] {
        catchup.contains { $0.days == row.catchupDays } ? catchup : catchup + [EveryChoice(days: row.catchupDays, label: "Every \(row.catchupDays) days")]
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Name", text: $row.name).textContentType(.name)
                    TextField(isChild ? "Son, daughter" : "Brother, Mum, uni friend", text: $row.relationship)
                    if !isPartner && !isChild {
                        Picker("Circle", selection: $row.circle) {
                            Text("Family").tag("family")
                            Text("Friend").tag("friend")
                        }
                    }
                }
                if isPartner {
                    Section {
                        Picker("Date night", selection: Binding(get: { row.datenightDays ?? 0 }, set: { row.datenightDays = $0 })) {
                            ForEach(Self.with(datenight, row.datenightDays ?? 0), id: \.days) { Text($0.label).tag($0.days) }
                        }
                        Picker("Her break day", selection: Binding(get: { row.breakDays ?? 0 }, set: { row.breakDays = $0 })) {
                            ForEach(Self.with(breaks, row.breakDays ?? 0), id: \.days) { Text($0.label).tag($0.days) }
                        }
                    } footer: {
                        Text("A gentle nudge when it's been longer than this. A break day is a day you've got covered so she can rest.")
                    }
                }
                if isChild {
                    Section {
                        TextField("Kinder or school, and the room", text: Binding(get: { row.school ?? "" }, set: { row.school = $0 }))
                        TextField("Teacher, drop-off times, what to bring, phone numbers",
                                  text: Binding(get: { row.schoolInfo ?? "" }, set: { row.schoolInfo = $0 }), axis: .vertical)
                            .lineLimit(2...8)
                    } header: {
                        Text("Kinder or school")
                    }
                }
                if !isPartner && !isChild {
                Section {
                    Picker("Catch up", selection: $row.catchupDays) {
                        ForEach(choices, id: \.days) { Text($0.label).tag($0.days) }
                    }
                    if !isNew {
                        Button("In touch today", systemImage: "hand.wave") {
                            inTouch(row)
                            row.inTouch = "In touch today"
                        }
                    }
                } footer: {
                    Text(isNew ? "A gentle nudge when it's been longer than this." : row.inTouch)
                }
                }
                Section("Birthday") {
                    Toggle("Has a birthday here", isOn: $hasBirthday)
                    if hasBirthday {
                        DatePicker("Day", selection: $birthday, displayedComponents: .date)
                        Toggle("I know the year", isOn: $knowYear)
                    }
                }
                Section {
                    ForEach($row.gifts, id: \.key) { $gift in
                        Button { gift.status = gift.status == "idea" ? "bought" : "idea" } label: {
                            Label(gift.text, systemImage: gift.status == "idea" ? "gift" : "checkmark.circle.fill")
                                .foregroundStyle(gift.status == "idea" ? Theme.Palette.textPrimary : Theme.Palette.textSecondary)
                        }
                    }
                    .onDelete { row.gifts.remove(atOffsets: $0) }
                    HStack {
                        TextField("Add a gift idea", text: $newGift).onSubmit(addGift)
                        Button("Add gift idea", systemImage: "plus.circle.fill", action: addGift)
                            .labelStyle(.iconOnly).disabled(!filled(newGift))
                    }
                } header: {
                    Text(isPartner ? "Things she mentions" : "Gift ideas")
                } footer: {
                    Text("Tap one when it's bought. Swipe to remove.")
                }
                Section("Notes") {
                    TextField(isChild ? "What they're into, sizes, allergies" : "Kids' names, what they're into", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? (isPartner ? "Your wife" : isChild ? "New child" : "New person") : row.name, canSave: filled(row.name)) {
                addGift()
                var out = row
                out.name = out.name.trimmingCharacters(in: .whitespaces)
                out.relationship = out.relationship.trimmingCharacters(in: .whitespaces)
                out.catchup = choices.first { $0.days == out.catchupDays }?.label ?? out.catchup
                if hasBirthday {
                    let parts = QuartersDay.calendar.dateComponents([.year, .month, .day], from: birthday)
                    out.birthday = Birthday(month: parts.month ?? 1, day: parts.day ?? 1, year: knowYear ? parts.year : nil)
                } else {
                    out.birthday = nil
                }
                save(out)
            }
        }
    }

    private var isPartner: Bool { row.circle == "partner" }
    private var isChild: Bool { row.circle == "child" }

    static func with(_ choices: [EveryChoice], _ days: Int) -> [EveryChoice] {
        choices.contains { $0.days == days } ? choices : choices + [EveryChoice(days: days, label: "Every \(days) days")]
    }

    private func addGift() {
        let text = newGift.trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty else { return }
        row.gifts.append(.blank(text))
        newGift = ""
    }
}

/// An anniversary or another day that comes round each year. Birthdays live on the person.
struct KeyDateEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: KeyDateRecord
    let people: [PersonRecord]
    let isNew: Bool
    let save: (KeyDateRecord) -> Void
    let remove: (KeyDateRecord) -> Void
    @State private var day: Date
    @State private var knowYear: Bool

    init(row: KeyDateRecord, people: [PersonRecord], isNew: Bool, save: @escaping (KeyDateRecord) -> Void,
         remove: @escaping (KeyDateRecord) -> Void) {
        _row = State(initialValue: row)
        self.people = people
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _knowYear = State(initialValue: row.year != nil)
        _day = State(initialValue: QuartersDay.calendar.date(from: DateComponents(year: row.year ?? 2020, month: row.month, day: row.day)) ?? .now)
    }

    private var who: String? { people.first { $0.key == row.person || String($0.id ?? -1) == row.person }?.name }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Kind", selection: $row.kind) {
                        Text("Anniversary").tag("anniversary")
                        Text("Other").tag("other")
                    }
                    TextField(row.person == nil ? "Our wedding anniversary" : "Optional name", text: $row.ownTitle)
                    Picker("Whose", selection: $row.person) {
                        Text("Nobody in particular").tag(String?.none)
                        ForEach(people, id: \.key) { Text($0.name).tag(Optional($0.key)) }
                    }
                }
                Section {
                    DatePicker("Day", selection: $day, displayedComponents: .date)
                    Toggle("Count the years", isOn: $knowYear)
                    Stepper("Remind me \(row.warnDays) day\(row.warnDays == 1 ? "" : "s") ahead", value: $row.warnDays, in: 0...60)
                }
                Section("Notes") {
                    TextField("Where we went last year", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New date" : "Date", canSave: filled(row.ownTitle) || row.person != nil) {
                var out = row
                let parts = QuartersDay.calendar.dateComponents([.year, .month, .day], from: day)
                out.month = parts.month ?? 1
                out.day = parts.day ?? 1
                out.year = knowYear ? parts.year : nil
                out.ownTitle = out.ownTitle.trimmingCharacters(in: .whitespaces)
                out.title = !out.ownTitle.isEmpty ? out.ownTitle : "\(who ?? "A")'s \(out.kind == "anniversary" ? "anniversary" : "day")"
                out.personName = who ?? ""
                save(out)
            }
        }
    }
}

/// A get-together: when, where, who from his people, and who's bringing what. "It happened" counts everyone as in touch.
struct GatheringEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: GatheringRecord
    let people: [PersonRecord]
    let isNew: Bool
    let save: (GatheringRecord) -> Void
    let remove: (GatheringRecord) -> Void
    @State private var day: Date
    @State private var hasTime: Bool
    @State private var time: Date
    @State private var newGuest = ""

    init(row: GatheringRecord, people: [PersonRecord], isNew: Bool, save: @escaping (GatheringRecord) -> Void,
         remove: @escaping (GatheringRecord) -> Void) {
        _row = State(initialValue: row)
        self.people = people
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _day = State(initialValue: QuartersDay.date(row.on) ?? .now)
        _hasTime = State(initialValue: !row.atTime.isEmpty)
        let bits = row.atTime.split(separator: ":").compactMap { Int($0) }
        _time = State(initialValue: QuartersDay.calendar.date(bySettingHour: bits.first ?? 18, minute: bits.count > 1 ? bits[1] : 0, second: 0, of: .now) ?? .now)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Family dinner", text: $row.title)
                    DatePicker("Day", selection: $day, displayedComponents: .date)
                    Toggle("Set a time", isOn: $hasTime)
                    if hasTime {
                        DatePicker("Time", selection: $time, displayedComponents: .hourAndMinute)
                    }
                    TextField("Where", text: $row.place)
                }
                if !people.isEmpty {
                    Section("Who") {
                        ForEach(people, id: \.key) { person in
                            let picked = row.people.contains(person.key) || row.people.contains(String(person.id ?? -1))
                            Button { toggle(person) } label: {
                                Label(person.name, systemImage: picked ? "checkmark.circle.fill" : "circle")
                                    .foregroundStyle(Theme.Palette.textPrimary)
                            }
                            .accessibilityAddTraits(picked ? .isSelected : [])
                        }
                    }
                }
                Section {
                    ForEach(row.guests.indices, id: \.self) { index in
                        HStack {
                            Text(row.guests[index].name)
                            TextField("Bringing", text: $row.guests[index].bringing).multilineTextAlignment(.trailing)
                                .foregroundStyle(Theme.Palette.textSecondary)
                        }
                    }
                    .onDelete { row.guests.remove(atOffsets: $0) }
                    HStack {
                        TextField("Add a guest", text: $newGuest).onSubmit(addGuest)
                        Button("Add guest", systemImage: "plus.circle.fill", action: addGuest)
                            .labelStyle(.iconOnly).disabled(!filled(newGuest))
                    }
                } header: {
                    Text("Who's bringing what")
                }
                Section("Notes") {
                    TextField("Menu, what to sort beforehand", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                Section {
                    Toggle("It happened", isOn: Binding(get: { row.status == "done" }, set: { row.status = $0 ? "done" : "planned" }))
                    if !isNew { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                } footer: {
                    Text("Everyone ticked above counts as in touch that day.")
                }
            }
            .editorChrome(isNew ? "New get-together" : "Get-together", canSave: filled(row.title)) {
                addGuest()
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                out.on = QuartersDay.string(day)
                out.atTime = hasTime ? Self.clock(time) : ""
                out.names = people.filter { out.people.contains($0.key) || out.people.contains(String($0.id ?? -1)) }.map(\.name)
                save(out)
            }
        }
    }

    private func toggle(_ person: PersonRecord) {
        let keys = [person.key, String(person.id ?? -1)]
        if row.people.contains(where: keys.contains) {
            row.people.removeAll { keys.contains($0) }
        } else {
            row.people.append(person.key)
        }
    }

    private func addGuest() {
        let name = newGuest.trimmingCharacters(in: .whitespaces)
        guard !name.isEmpty else { return }
        row.guests.append(Guest(name: name, bringing: ""))
        newGuest = ""
    }

    static func clock(_ date: Date) -> String {
        let parts = QuartersDay.calendar.dateComponents([.hour, .minute], from: date)
        return String(format: "%02d:%02d", parts.hour ?? 0, parts.minute ?? 0)
    }
}
