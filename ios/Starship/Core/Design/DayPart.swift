import SwiftUI

/// Morning, day, evening or night, worked out on the phone so it is right even offline.
nonisolated enum DayPart: String, CaseIterable, Sendable {
    case morning, day, evening, night

    init(_ date: Date, calendar: Calendar = .current) {
        switch calendar.component(.hour, from: date) {
        case 5..<12: self = .morning
        case 12..<17: self = .day
        case 17..<21: self = .evening
        default: self = .night
        }
    }

    var label: String {
        switch self {
        case .morning: "Morning"
        case .day: "Day"
        case .evening: "Evening"
        case .night: "Night"
        }
    }

    var symbol: String {
        switch self {
        case .morning: "sunrise.fill"
        case .day: "sun.max.fill"
        case .evening: "sunset.fill"
        case .night: "moon.stars.fill"
        }
    }

    /// How bright the rooms' lighting runs: full in the day, softer into the evening and night.
    var ambient: Double {
        switch self {
        case .morning: 0.9
        case .day: 1
        case .evening: 0.8
        case .night: 0.6
        }
    }
}

extension NowStrip {
    /// Hide the strip once what it describes has ended (say the app opens from an old cache).
    func isCurrent(at date: Date) -> Bool {
        guard let until, let end = ServerDate.parse(until) else { return true }
        return end > date
    }

    var symbol: String {
        switch mode {
        case "work": "briefcase.fill"
        case "event": "calendar"
        case "routine": "repeat"
        case "rest": "moon.zzz.fill"
        case "soon": "clock.fill"
        default: "sparkles"
        }
    }
}
