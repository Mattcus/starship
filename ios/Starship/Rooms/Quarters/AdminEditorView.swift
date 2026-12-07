import SwiftUI

/// Add or change one life admin item: a renewal, an appointment, an enrolment or a document.
struct AdminEditorView: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: AdminRecord
    let kinds: [AdminKind]
    let save: (AdminRecord) -> Void
    let remove: ((AdminRecord) -> Void)?
    @State private var hasDate: Bool
    @State private var day: Date
    @State private var time: Date
    @State private var cost: String

    static let repeats = [0, 1, 3, 6, 12, 24, 36, 60, 120]
    static let warnings = [0, 1, 2, 3, 7, 14, 21, 30, 60, 90]

    init(row: AdminRecord, kinds: [AdminKind], save: @escaping (AdminRecord) -> Void, remove: ((AdminRecord) -> Void)?) {
        _row = State(initialValue: row)
        self.kinds = kinds
        self.save = save
        self.remove = remove
        _hasDate = State(initialValue: row.due != nil)
        _day = State(initialValue: QuartersDay.date(row.due) ?? .now)
        let bits = row.dueTime.split(separator: ":").compactMap { Int($0) }
        _time = State(initialValue: Calendar.melbourne.date(from: DateComponents(year: 2026, month: 1, day: 1,
                                                                                hour: bits.first ?? 9, minute: bits.count > 1 ? bits[1] : 0)) ?? .now)
        _cost = State(initialValue: row.costCents.map { String(format: "%.2f", Double($0) / 100) } ?? "")
    }

    private var isNew: Bool { remove == nil }
    private var label: String { kinds.first { $0.key == row.kind }?.label.dropLast().description ?? "Item" }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    if isNew {
                        Picker("Kind", selection: $row.kind) {
                            ForEach(kinds) { Text(String($0.label.dropLast())).tag($0.key) }
                        }
                        .onChange(of: row.kind) { _, kind in
                            row.warnDays = kinds.first { $0.key == kind }?.warnDays ?? row.warnDays
                            row.repeatMonths = kind == "renewal" ? 12 : 0
                            hasDate = kind != "document"
                        }
                    }
                    TextField(placeholder, text: $row.title)
                    TextField("Who it's for (optional)", text: $row.person)
                }
                if row.kind == "document" {
                    Section("Where it's kept") {
                        TextField("Filing cabinet, top drawer", text: $row.keptAt)
                    }
                }
                Section(row.kind == "document" ? "Expiry (optional)" : "When") {
                    if row.kind == "document" {
                        Toggle("Has an expiry date", isOn: $hasDate)
                    }
                    if hasDate || row.kind != "document" {
                        DatePicker(row.kind == "renewal" ? "Due" : "Date", selection: $day, displayedComponents: .date)
                        if row.kind == "appointment" {
                            DatePicker("Time", selection: $time, displayedComponents: .hourAndMinute)
                        }
                        Picker("Remind me", selection: $row.warnDays) {
                            ForEach(Self.warnings(including: row.warnDays), id: \.self) { Text(Self.warnLabel($0)).tag($0) }
                        }
                        if row.kind != "appointment" {
                            Picker("Repeats", selection: $row.repeatMonths) {
                                ForEach(Self.repeats(including: row.repeatMonths), id: \.self) { Text(Self.repeatLabel($0)).tag($0) }
                            }
                        }
                    }
                }
                if row.kind == "appointment" {
                    Section("Where") { TextField("Clinic or address", text: $row.place) }
                }
                if row.kind == "renewal" || row.kind == "enrolment" {
                    Section("Cost (optional)") {
                        TextField("$0.00", text: $cost).keyboardType(.decimalPad)
                    }
                }
                Section("Notes") {
                    TextField("Anything worth remembering", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if let remove {
                    Section {
                        Button("Remove", role: .destructive) { remove(row); dismiss() }
                    }
                }
            }
            .navigationTitle(isNew ? "New \(label.lowercased())" : label)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { finish() }
                        .disabled(row.title.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
        }
    }

    private var placeholder: String {
        switch row.kind {
        case "renewal": "Car rego"
        case "appointment": "Dentist"
        case "enrolment": "Kinder 2028"
        default: "Passports"
        }
    }

    private func finish() {
        var out = row
        out.title = out.title.trimmingCharacters(in: .whitespaces)
        out.due = hasDate || out.kind != "document" ? QuartersDay.string(day) : nil
        if out.kind == "appointment" {
            let parts = Calendar.melbourne.dateComponents([.hour, .minute], from: time)
            out.dueTime = String(format: "%02d:%02d", parts.hour ?? 9, parts.minute ?? 0)
            out.repeatMonths = 0
        } else {
            out.dueTime = ""
        }
        let dollars = Double(cost.replacingOccurrences(of: "$", with: "").replacingOccurrences(of: ",", with: ""))
        out.costCents = dollars.map { Int(($0 * 100).rounded()) }
        if out.status == "done" && out.due != row.due { out.status = "open" }  // a new date reopens it
        out.when = ""
        save(out)
        dismiss()
    }

    static func warnings(including value: Int) -> [Int] { Array(Set(warnings + [value])).sorted() }
    static func repeats(including value: Int) -> [Int] { Array(Set(repeats + [value])).sorted() }

    static func warnLabel(_ days: Int) -> String {
        switch days {
        case 0: "On the day"
        case 1: "A day before"
        case 7: "A week before"
        case 14: "Two weeks before"
        case 30: "A month before"
        case 60: "Two months before"
        case 90: "Three months before"
        default: "\(days) days before"
        }
    }

    static func repeatLabel(_ months: Int) -> String {
        switch months {
        case 0: "Once"
        case 1: "Every month"
        case 12: "Every year"
        case let m where m % 12 == 0: "Every \(m / 12) years"
        default: "Every \(months) months"
        }
    }
}
