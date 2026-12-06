import Foundation

/// The Observatory (Phase 4, slice A), from /api/v2/observatory.
nonisolated struct ObservatoryScreen: Codable, Sendable {
    var date: String
    var calm: CalmState?
    var calmOptions: [CalmOption]
    var today: CheckInRecord?
    var suggestLowEnergy: Bool
    var recent: [CheckInRecord]
    var week: CheckInWeek?
    var moodWords: [String: String]
    var energyWords: [String: String]
}

/// Calm mode: the whole crew is quiet until `until`.
nonisolated struct CalmState: Codable, Hashable, Sendable {
    var kind: String
    var until: String
    var label: String
}

nonisolated struct CalmOption: Codable, Hashable, Sendable {
    let key: String
    let label: String
}

nonisolated struct CheckInRecord: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let mood: Int
    let energy: Int
    var note: String
    let moodWord: String
    let energyWord: String
    let createdAt: String?
}

nonisolated struct CheckInWeek: Codable, Hashable, Sendable {
    let mood: Double
    let energy: Double
    let count: Int
}

enum Observatory {
    static let moodSymbols = [1: "cloud.rain.fill", 2: "cloud.fill", 3: "cloud.sun.fill", 4: "sun.max.fill", 5: "sparkles"]
    static let energySymbols = [1: "battery.0percent", 2: "battery.25percent", 3: "battery.50percent", 4: "battery.75percent", 5: "battery.100percent"]
    static let moodWords = [1: "Rough", 2: "Low", 3: "Okay", 4: "Good", 5: "Great"]
    static let energyWords = [1: "Empty", 2: "Low", 3: "Steady", 4: "Good", 5: "Full"]
    static let lowEnergy = 2

    /// "Crew quiet until 3 pm", worked out on the phone too, so calm shows at once (even offline).
    static func calmLabel(until: Date) -> String {
        "Crew quiet until " + until.formatted(.dateTime.hour().minute()).lowercased()
            .replacingOccurrences(of: ":00", with: "")
    }

    /// The same lengths the ship uses: an hour, tonight (until 7am) or all day (until midnight).
    static func calmEnd(_ kind: String, from now: Date = .now, calendar: Calendar = .melbourne) -> Date {
        switch kind {
        case "hour": return now.addingTimeInterval(3600)
        case "tonight":
            let start = calendar.startOfDay(for: now)
            let seven = calendar.date(byAdding: .hour, value: 7, to: start)!
            return now < seven ? seven : calendar.date(byAdding: .day, value: 1, to: seven)!
        default:
            return calendar.date(byAdding: .day, value: 1, to: calendar.startOfDay(for: now))!
        }
    }
}

extension Calendar {
    static var melbourne: Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Australia/Melbourne") ?? .current
        return calendar
    }
}
