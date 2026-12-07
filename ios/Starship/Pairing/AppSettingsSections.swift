import SwiftUI

/// Settings › Ship status: online or not, and when the ship last answered.
struct ShipStatusRow: View {
    @Environment(AppModel.self) private var app

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Image(systemName: app.isOffline ? "wifi.slash" : "checkmark.circle.fill")
                .foregroundStyle(app.isOffline ? Theme.Palette.warning : Theme.Palette.success)
            VStack(alignment: .leading, spacing: 2) {
                Text(app.isOffline ? "Offline" : "Online")
                Text(Self.lastAnswered(app.lastAnswered))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
        .accessibilityElement(children: .combine)
    }

    static func lastAnswered(_ date: Date?, now: Date = .now) -> String {
        guard let date else { return "Hasn't answered yet" }
        if now.timeIntervalSince(date) < 60 { return "Last answered just now" }
        return "Last answered \(date.formatted(.relative(presentation: .named, unitsStyle: .wide)))"
    }
}

/// Settings › AI spending: read only. The caps live on the Mac and are never changed from the phone.
struct AISpendingSection: View {
    let spending: AISpending?

    var body: some View {
        Section {
            if let spending {
                if !spending.configured {
                    Text("Claude isn't set up on the ship. Local models do everything.")
                        .foregroundStyle(Theme.Palette.textSecondary)
                }
                VStack(alignment: .leading, spacing: 6) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(AISpending.dollars(spending.monthSpendCents)).font(Theme.Font.heading)
                        Text("of \(AISpending.dollars(spending.monthSpendLimitCents)) this month")
                            .foregroundStyle(Theme.Palette.textSecondary)
                    }
                    ProgressView(value: min(spending.share, 1))
                        .tint(spending.warning == nil ? Theme.Palette.accent : Theme.Palette.warning)
                        .accessibilityLabel("Share of the cap used")
                        .accessibilityValue("\(Int((min(spending.share, 1) * 100).rounded())) percent")
                }
                LabeledContent("Calls today", value: "\(spending.todayCalls) of \(spending.todayLimit)")
                LabeledContent("Calls this month", value: "\(spending.monthCalls) of \(spending.monthCallLimit)")
                LabeledContent("Resets", value: spending.resetsAt.formatted(.dateTime.day().month(.wide)))
                if let warning = spending.warning {
                    Label(warning, systemImage: "exclamationmark.triangle.fill")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                }
            } else {
                Text("Shows once the ship has answered.").foregroundStyle(Theme.Palette.textSecondary)
            }
        } header: {
            Text("AI spending")
        } footer: {
            Text("Read only. The caps are set on the Mac and can't be changed from the phone.")
        }
    }
}

/// Settings › Notifications: the daily budget and quiet hours. Saved through the offline queue.
struct NotificationBudgetSection: View {
    @Environment(AppModel.self) private var app
    let budget: NotificationBudget?
    let saved: (NotificationBudget) -> Void

    var body: some View {
        Section {
            if let budget {
                Toggle("Notifications", isOn: Binding(get: { budget.enabled }, set: { on in
                    save(NotificationChange(enabled: on)) { $0.enabled = on }
                }))
                Stepper(value: Binding(get: { budget.maxPerDay }, set: { count in
                    save(NotificationChange(maxPerDay: count)) { $0.maxPerDay = count }
                }), in: 1...20) {
                    LabeledContent("At most a day", value: "\(budget.maxPerDay)")
                }
                .disabled(!budget.enabled)
                if let range = budget.quietRange {
                    DatePicker("Quiet from", selection: time(range.start) { start in
                        NotificationBudget.hours(start: start, end: range.end)
                    }, displayedComponents: .hourAndMinute)
                    DatePicker("Quiet until", selection: time(range.end) { end in
                        NotificationBudget.hours(start: range.start, end: end)
                    }, displayedComponents: .hourAndMinute)
                }
            } else {
                Text("Shows once the ship has answered.").foregroundStyle(Theme.Palette.textSecondary)
            }
        } header: {
            Text("Notifications")
        } footer: {
            Text("Every crew nudge counts against the daily budget. Nothing comes through in quiet hours.")
        }
    }

    private func save(_ change: NotificationChange, _ edit: (inout NotificationBudget) -> Void) {
        guard var next = budget else { return }
        edit(&next)
        saved(next)
        Task { await app.saveNotifications(change) }
    }

    /// A time picker bound to minutes past midnight; changing it saves the new quiet hours.
    private func time(_ minutes: Int, hours: @escaping (Int) -> String) -> Binding<Date> {
        let calendar = Calendar.current
        return Binding(
            get: { calendar.date(bySettingHour: minutes / 60, minute: minutes % 60, second: 0, of: .now) ?? .now },
            set: { date in
                let parts = calendar.dateComponents([.hour, .minute], from: date)
                let text = hours((parts.hour ?? 0) * 60 + (parts.minute ?? 0))
                save(NotificationChange(quietHours: text)) { $0.quietHours = text }
            })
    }
}

/// Settings › Export everything: one JSON file of every table (no tokens or keys), shared from the phone.
struct ExportSection: View {
    @Environment(AppModel.self) private var app
    @State private var file: URL?
    @State private var working = false
    @State private var message: String?

    var body: some View {
        Section {
            if let file {
                ShareLink(item: file) { Label("Share \(file.lastPathComponent)", systemImage: "square.and.arrow.up") }
            }
            Button {
                Task { await run() }
            } label: {
                HStack {
                    Label(file == nil ? "Export everything" : "Export again", systemImage: "shippingbox")
                    if working { Spacer(); ProgressView() }
                }
            }
            .disabled(working)
            if let message {
                Text(message).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
        } header: {
            Text("Your data")
        } footer: {
            Text("Everything in the ship as one JSON file. Tokens, keys and push details are left out. Needs the ship in reach.")
        }
    }

    private func run() async {
        working = true
        message = nil
        do {
            file = try await app.exportEverything()
        } catch {
            message = (error as? APIError)?.message ?? "Couldn't export. Try again with the ship in reach."
        }
        working = false
    }
}
