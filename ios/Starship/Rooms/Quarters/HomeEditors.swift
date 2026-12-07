import SwiftUI

/// Shared bits for the Quarters' small forms: Cancel and Save, and a Remove at the bottom for a saved row.
private struct EditorChrome: ViewModifier {
    @Environment(\.dismiss) private var dismiss
    let title: String
    let canSave: Bool
    let save: () -> Void

    func body(content: Content) -> some View {
        content
            .navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(); dismiss() }.disabled(!canSave)
                }
            }
    }
}

private extension View {
    func editorChrome(_ title: String, canSave: Bool, save: @escaping () -> Void) -> some View {
        modifier(EditorChrome(title: title, canSave: canSave, save: save))
    }
}

private func filled(_ text: String) -> Bool { !text.trimmingCharacters(in: .whitespaces).isEmpty }

/// A repeating job: what, how often, when next, and whether it's a "the night before" job like the bins.
struct HomeJobEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: HomeJobRecord
    let every: [EveryChoice]
    let isNew: Bool
    let save: (HomeJobRecord) -> Void
    let remove: (HomeJobRecord) -> Void
    @State private var day: Date

    init(row: HomeJobRecord, every: [EveryChoice], isNew: Bool, save: @escaping (HomeJobRecord) -> Void,
         remove: @escaping (HomeJobRecord) -> Void) {
        _row = State(initialValue: row)
        self.every = every
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _day = State(initialValue: QuartersDay.date(row.nextDue) ?? .now)
    }

    private var choices: [EveryChoice] {
        every.contains { $0.days == row.everyDays } ? every : every + [EveryChoice(days: row.everyDays, label: "Every \(row.everyDays) days")]
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Bins out", text: $row.title)
                    Picker("How often", selection: $row.everyDays) {
                        ForEach(choices, id: \.days) { Text($0.label).tag($0.days) }
                    }
                    DatePicker("Next", selection: $day, displayedComponents: .date)
                }
                Section {
                    Toggle("Remind me the evening before", isOn: $row.eveningBefore)
                } footer: {
                    Text("Shows on the Bridge from 4 pm the day before, like bin night.")
                }
                Section("Notes") {
                    TextField("Which bins, where the filter is", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New job" : "Job", canSave: filled(row.title)) {
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                out.nextDue = QuartersDay.string(day)
                out.every = choices.first { $0.days == out.everyDays }?.label ?? out.every
                out.pressing = QuartersDay.gap(out.nextDue).map { $0 <= out.warnDays } ?? false
                out.when = ""
                save(out)
            }
        }
    }
}

/// A project with a few steps to tick.
struct ProjectEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: HomeProjectRecord
    let isNew: Bool
    let save: (HomeProjectRecord) -> Void
    let remove: (HomeProjectRecord) -> Void
    @State private var budget: String
    @State private var newStep = ""

    init(row: HomeProjectRecord, isNew: Bool, save: @escaping (HomeProjectRecord) -> Void, remove: @escaping (HomeProjectRecord) -> Void) {
        _row = State(initialValue: row)
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _budget = State(initialValue: Dollars.text(row.budgetCents))
    }

    var body: some View {
        NavigationStack {
            Form {
                Section { TextField("Paint the study", text: $row.title) }
                Section("Steps") {
                    ForEach($row.steps, id: \.self) { $step in
                        Button { step.done.toggle() } label: {
                            Label(step.text, systemImage: step.done ? "checkmark.circle.fill" : "circle")
                                .foregroundStyle(step.done ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                        }
                    }
                    .onDelete { row.steps.remove(atOffsets: $0) }
                    .onMove { row.steps.move(fromOffsets: $0, toOffset: $1) }
                    HStack {
                        TextField("Add a step", text: $newStep).onSubmit(addStep)
                        Button("Add step", systemImage: "plus.circle.fill", action: addStep)
                            .labelStyle(.iconOnly).disabled(!filled(newStep))
                    }
                }
                Section("Budget (optional)") {
                    TextField("$0", text: $budget).keyboardType(.decimalPad)
                }
                Section("Notes") {
                    TextField("Colours, sizes, who to call", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                Section {
                    Toggle("Finished", isOn: Binding(get: { row.status == "done" }, set: { row.status = $0 ? "done" : "open" }))
                    if !isNew { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New project" : "Project", canSave: filled(row.title)) {
                addStep()
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                out.budgetCents = Dollars.cents(budget)
                out.doneSteps = out.steps.filter(\.done).count
                out.nextStep = out.steps.first { !$0.done }?.text ?? ""
                save(out)
            }
        }
    }

    private func addStep() {
        let text = newStep.trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty else { return }
        row.steps.append(ProjectStep(text: text, done: false))
        newStep = ""
    }
}

/// Something wanted: a price and a link. "Got it" keeps it for history.
struct WishEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: WishRecord
    let isNew: Bool
    let save: (WishRecord) -> Void
    let remove: (WishRecord) -> Void
    @State private var price: String

    init(row: WishRecord, isNew: Bool, save: @escaping (WishRecord) -> Void, remove: @escaping (WishRecord) -> Void) {
        _row = State(initialValue: row)
        self.isNew = isNew
        self.save = save
        self.remove = remove
        _price = State(initialValue: Dollars.text(row.priceCents))
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(row.forPerson == "home" ? "Outdoor setting" : "What she mentioned", text: $row.title)
                    TextField("Price (optional)", text: $price).keyboardType(.decimalPad)
                    TextField("Link (optional)", text: $row.link).keyboardType(.URL).textInputAutocapitalization(.never)
                }
                Section("Notes") {
                    TextField("Colour, size, where you saw it", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                Section {
                    Toggle("Got it", isOn: Binding(get: { row.status == "got" }, set: { row.status = $0 ? "got" : "wanted" }))
                    if !isNew { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New wish" : "Wish", canSave: filled(row.title)) {
                var out = row
                out.title = out.title.trimmingCharacters(in: .whitespaces)
                out.priceCents = Dollars.cents(price)
                save(out)
            }
        }
    }
}

/// A warranty: the item, where and when it came from, when cover ends, and a link to the manual or receipt.
struct WarrantyEditor: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(\.openURL) private var openURL
    @State var row: WarrantyRecord
    let isNew: Bool
    let save: (WarrantyRecord) -> Void
    let remove: (WarrantyRecord) -> Void
    @State private var bought: Date
    @State private var ends: Date
    @State private var hasEnd: Bool

    init(row: WarrantyRecord, isNew: Bool, save: @escaping (WarrantyRecord) -> Void, remove: @escaping (WarrantyRecord) -> Void) {
        _row = State(initialValue: row)
        self.isNew = isNew
        self.save = save
        self.remove = remove
        let boughtOn = QuartersDay.date(row.boughtOn) ?? .now
        _bought = State(initialValue: boughtOn)
        _ends = State(initialValue: QuartersDay.date(row.endsOn) ?? Calendar.current.date(byAdding: .year, value: 1, to: boughtOn) ?? .now)
        _hasEnd = State(initialValue: row.endsOn != nil || isNew)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Fridge", text: $row.item)
                    TextField("Where it's from", text: $row.boughtAt)
                    DatePicker("Bought", selection: $bought, displayedComponents: .date)
                }
                Section {
                    Toggle("Has a warranty end date", isOn: $hasEnd)
                    if hasEnd { DatePicker("Cover ends", selection: $ends, displayedComponents: .date) }
                } footer: {
                    Text("It shows on Pressing a month before cover ends.")
                }
                Section("Manual or receipt") {
                    TextField("Link", text: $row.link).keyboardType(.URL).textInputAutocapitalization(.never)
                    if let url = URL(string: row.link), url.scheme?.hasPrefix("http") == true {
                        Button("Open link", systemImage: "arrow.up.right.square") { openURL(url) }
                    }
                }
                Section("Notes") {
                    TextField("Model number, serial", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "New warranty" : "Warranty", canSave: filled(row.item)) {
                var out = row
                out.item = out.item.trimmingCharacters(in: .whitespaces)
                out.boughtOn = QuartersDay.string(bought)
                out.endsOn = hasEnd ? QuartersDay.string(ends) : nil
                out.when = ""
                save(out)
            }
        }
    }
}
