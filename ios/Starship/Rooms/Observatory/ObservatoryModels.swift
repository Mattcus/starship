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
    // Slice B. Optional so a copy cached before it still loads.
    var log: [LogEntryRecord]?
    var logPrompt: String?
    var wins: [WinWeek]?
    var load: WeekLoad?
    var restOptions: [CalmOption]?
    var winddown: WindDownState?
    var health: ObservatoryHealth?  // slice C: last night's sleep and resting heart rate, if Health is connected
}

nonisolated struct ObservatoryHealth: Codable, Hashable, Sendable {
    let sleepMinutes: Double?
    let sleep: String?
    let restingHr: Int?
    let poorSleep: Bool
}

/// A captain's log entry.
nonisolated struct LogEntryRecord: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var text: String
    let day: String
    let createdAt: String?
}

/// One week of the wins log, Monday to Sunday.
nonisolated struct WinWeek: Codable, Hashable, Identifiable, Sendable {
    let start: String
    let label: String
    var wins: [WinRecord]
    var id: String { start }
}

nonisolated struct WinRecord: Codable, Hashable, Identifiable, Sendable {
    let kind: String  // mission, quest, money, freedom, routine, habit, outfit, workout, own
    var id: String { "\(kind)-\(ownId ?? 0)-\(day)-\(title)" }
    let ownId: Int?
    let title: String
    let detail: String
    let day: String
    let symbol: String

    enum CodingKeys: String, CodingKey { case kind, ownId = "id", title, detail, day, symbol }
}

/// The next seven days, each light, normal, heavy or rest.
nonisolated struct WeekLoad: Codable, Hashable, Sendable {
    var days: [LoadDay]
    var couldGive: [GiveOption]
    var heavyDays: Int
}

nonisolated struct LoadDay: Codable, Hashable, Identifiable, Sendable {
    let date: String
    let weekday: String
    let dayType: String
    let dayLabel: String
    var level: String
    let score: Double
    let summary: String
    let eventMinutes: Int
    let events: [LoadEvent]
    let missions: [LoadMission]
    let invoices: [LoadItem]
    let ghosts: [LoadItem]
    var rest: [LoadRest]
    var id: String { date }
}

nonisolated struct LoadEvent: Codable, Hashable, Sendable {
    let title: String
    let startAt: String
}

nonisolated struct LoadMission: Codable, Hashable, Sendable {
    let id: Int
    let title: String
    let quest: String
    let fixed: Bool
}

nonisolated struct LoadItem: Codable, Hashable, Sendable {
    let id: Int
    let title: String
}

nonisolated struct LoadRest: Codable, Hashable, Sendable {
    let id: Int
    let title: String
    let status: String
}

/// Something that could give on a heavy day: move a mission, or skip a ghost block.
nonisolated struct GiveOption: Codable, Hashable, Identifiable, Sendable {
    let kind: String  // move or skip
    let taskId: Int?
    let blockId: Int?
    let title: String
    let detail: String
    let from: String
    let to: String?
    let label: String
    var id: String { "\(kind)-\(taskId ?? blockId ?? 0)" }
}

nonisolated struct WindDownState: Codable, Hashable, Sendable {
    var time: String?
    var routine: WindDownRoutine?
}

nonisolated struct WindDownRoutine: Codable, Hashable, Sendable {
    let id: Int
    let title: String
}

/// Calm mode: the whole crew is quiet until `until`.
nonisolated struct CalmState: Codable, Hashable, Sendable {
    var kind: String  // hour, tonight, day, or rest (a confirmed evening off or rest day)
    var until: String
    var label: String
    var canEnd: Bool? = true  // a rest block ends by itself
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
    static let levelWords = ["light": "Light", "normal": "Normal", "heavy": "Heavy", "rest": "Rest"]

    /// "Mon 7 Dec" from "2026-12-07".
    static func dayName(_ iso: String) -> String {
        guard let date = dayDate(iso) else { return iso }
        return date.formatted(.dateTime.weekday(.abbreviated).day().month(.abbreviated))
    }

    static func dayDate(_ iso: String) -> Date? {
        let parts = iso.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return nil }
        return Calendar.melbourne.date(from: DateComponents(year: parts[0], month: parts[1], day: parts[2], hour: 12))
    }

    /// Today in Melbourne, as the ship writes dates.
    static func todayISO(_ now: Date = .now) -> String {
        let parts = Calendar.melbourne.dateComponents([.year, .month, .day], from: now)
        return String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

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
