import SwiftUI

/// How Sasha picks outfits: the style rules (Marcus edits them here; Sasha can only propose changes for approval)
/// and how dressy each upcoming event and calendar is. Opens from cache; changes queue offline.
struct StyleSheet: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var loader = ScreenLoader<StyleScreen>(key: "wardrobe-style", path: "api/v2/wardrobe/style")
    var changed: () -> Void = {}

    var body: some View {
        NavigationStack {
            Form {
                if let screen = loader.value {
                    Section {
                        ForEach(screen.rules) { rule in ruleRow(rule) }
                    } header: { Text("Style rules") } footer: {
                        Text("Sasha can suggest a change in chat; it only takes effect when you approve it.")
                    }
                    if !screen.dress.events.isEmpty {
                        Section("Coming up") {
                            ForEach(screen.dress.events) { event in
                                levelPicker(event.title, detail: event.calendarLevel.isEmpty ? event.calendar : "\(event.calendar) · \(screen.dress.levels[event.calendarLevel] ?? "")",
                                            level: event.level, levels: screen.dress.levels) { level in
                                    set { $0.dress.events = $0.dress.events.map { $0.title == event.title ? with($0) { $0.level = level } : $0 } }
                                    Task { await app.setDressLevel(title: event.title, level: level); changed() }
                                }
                            }
                        }
                    }
                    if !screen.dress.calendars.isEmpty {
                        Section {
                            ForEach(screen.dress.calendars) { calendar in
                                levelPicker(calendar.name, detail: "", level: calendar.level, levels: screen.dress.levels) { level in
                                    set { $0.dress.calendars = $0.dress.calendars.map { $0.name == calendar.name ? with($0) { $0.level = level } : $0 } }
                                    Task { await app.setDressLevel(calendar: calendar.name, level: level); changed() }
                                }
                            }
                        } header: { Text("Whole calendars") } footer: {
                            Text("An event's own setting wins over its calendar's.")
                        }
                    }
                } else if let message = loader.errorMessage {
                    Text(message).foregroundStyle(Theme.Palette.textSecondary)
                } else {
                    ProgressView().tint(Theme.Palette.accent)
                }
            }
            .navigationTitle("How Sasha picks")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .refreshable { await loader.refresh(using: app) }
            .task { await loader.load(using: app) }
        }
    }

    @ViewBuilder private func ruleRow(_ rule: StyleRule) -> some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            switch rule.kind {
            case "toggle":
                Toggle(rule.label, isOn: Binding(get: { rule.value.bool }, set: { save(rule, .bool($0)) }))
            case "choice":
                Picker(rule.label, selection: Binding(get: { rule.value.text }, set: { save(rule, .text($0)) })) {
                    ForEach(rule.choices, id: \.key) { Text($0.label).tag($0.key) }
                }
            default:
                Stepper(value: Binding(get: { rule.value.int }, set: { save(rule, .int($0)) }),
                        in: (rule.min ?? 0)...(rule.max ?? 100)) {
                    HStack {
                        Text(rule.label)
                        Spacer()
                        Text(StyleSheet.shown(rule)).foregroundStyle(Theme.Palette.accent).monospacedDigit()
                    }
                }
            }
            Text(rule.description).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if !rule.setBy.isEmpty && rule.setBy.lowercased() != "marcus" {
                Text("Set by \(rule.setBy)\(rule.why.isEmpty ? "" : ": \(rule.why)")")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    private func levelPicker(_ title: String, detail: String, level: String, levels: [String: String],
                             choose: @escaping (String) -> Void) -> some View {
        HStack {
            VStack(alignment: .leading) {
                Text(title).lineLimit(2)
                if !detail.isEmpty { Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
            }
            Spacer(minLength: Theme.Space.s)
            Picker(title, selection: Binding(get: { level }, set: choose)) {
                Text("Not set").tag("")
                ForEach(Dress.order.filter { levels[$0] != nil }, id: \.self) { Text(levels[$0] ?? $0).tag($0) }
            }
            .labelsHidden()
            .fixedSize()
        }
    }

    private func save(_ rule: StyleRule, _ value: StyleValue) {
        set { $0.rules = $0.rules.map { $0.key == rule.key ? with($0) { $0.value = value; $0.setBy = "marcus"; $0.why = "" } : $0 } }
        Task { await app.setStyleRule(rule.key, value); changed() }
    }

    private func set(_ change: (inout StyleScreen) -> Void) {
        loader.update { screen in change(&screen) }
    }

    /// "3 · smart casual" for a formality scale, "15°" for temperatures, "40%" for rain.
    static func shown(_ rule: StyleRule) -> String {
        let value = rule.value.int
        switch rule.key {
        case "office_formality", "home_formality": return ["", "Lounge", "Casual", "Smart casual", "Smart", "Formal"][min(max(value, 0), 5)]
        case "outer_below": return "\(value)°"
        case "rain_outer_from": return "\(value)%"
        case "repeat_days": return value == 1 ? "1 day" : "\(value) days"
        default: return "\(value)"
        }
    }
}

private func with<T>(_ value: T, _ change: (inout T) -> Void) -> T {
    var copy = value
    change(&copy)
    return copy
}
