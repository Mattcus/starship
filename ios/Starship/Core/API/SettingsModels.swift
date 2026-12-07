import Foundation

/// App-wide Settings from the ship (catch-up slice C). Cached, so Settings shows the last known figures offline.
nonisolated struct SettingsScreen: Codable, Hashable, Sendable {
    var ship: ShipStatus
    var ai: AISpending
    var notifications: NotificationBudget

    nonisolated struct ShipStatus: Codable, Hashable, Sendable {
        var answeredAt: Date
    }
}

/// Claude spending, read only: the caps live on the Mac and are never changed from the phone.
nonisolated struct AISpending: Codable, Hashable, Sendable {
    var configured: Bool
    var todayCalls: Int
    var todayLimit: Int
    var monthCalls: Int
    var monthCallLimit: Int
    var monthSpendCents: Int
    var monthSpendLimitCents: Int
    var share: Double
    var warning: String?
    var resetsAt: Date

    static func dollars(_ cents: Int) -> String {
        String(format: "US$%.2f", Double(cents) / 100)
    }
}

/// How many notifications a day at most, and when the ship stays quiet.
nonisolated struct NotificationBudget: Codable, Hashable, Sendable {
    var enabled: Bool
    var maxPerDay: Int
    var quietHours: String

    /// "22:00-08:00" → (22:00, 08:00) as minutes past midnight.
    var quietRange: (start: Int, end: Int)? {
        let parts = quietHours.split(separator: "-").map { $0.trimmingCharacters(in: .whitespaces) }
        guard parts.count == 2, let start = Self.minutes(parts[0]), let end = Self.minutes(parts[1]) else { return nil }
        return (start, end)
    }

    static func minutes(_ text: String) -> Int? {
        let bits = text.split(separator: ":").compactMap { Int($0) }
        guard bits.count == 2, (0..<24).contains(bits[0]), (0..<60).contains(bits[1]) else { return nil }
        return bits[0] * 60 + bits[1]
    }

    static func text(_ minutes: Int) -> String {
        String(format: "%02d:%02d", minutes / 60 % 24, minutes % 60)
    }

    static func hours(start: Int, end: Int) -> String { "\(text(start))-\(text(end))" }
}

nonisolated struct NotificationChange: Codable, Hashable, Sendable {
    var enabled: Bool?
    var maxPerDay: Int?
    var quietHours: String?
}
