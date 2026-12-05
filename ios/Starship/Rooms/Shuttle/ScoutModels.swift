import Foundation

/// The Scout's week from `GET /api/v2/scout`: who the Scout is, and this week's picks.
nonisolated struct ScoutDigest: Codable, Hashable, Sendable {
    var scout: CrewInfo?
    var weekOf: String
    var open: Int
    var newThisWeek: Int
    var closing: [Int]
    var picks: [ScoutPick]
}

/// One pick: the opportunity, and why it ranks where it does (anchor income, then fit, then effort).
nonisolated struct ScoutPick: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var organisation: String?
    var fit: Int?
    var dates: [OpportunityDate]?
    var phoneStage: String
    var reason: String
    var anchor: Bool
    var newThisWeek: Bool
    var closesThisWeek: Bool
}

enum ScoutWords {
    /// "Week of 6 Dec · 2 new".
    static func week(_ digest: ScoutDigest) -> String {
        let start = NavCalendar.date(digest.weekOf).map { $0.formatted(.dateTime.day().month(.abbreviated)) } ?? digest.weekOf
        let fresh = digest.newThisWeek == 0 ? "nothing new yet" : "\(digest.newThisWeek) new"
        return "Week of \(start) · \(fresh)"
    }

    /// Shortlisted is the usual place for a pick, so only the exceptions get a line: still in Found, new, or closing soon.
    static func tagged(_ pick: ScoutPick) -> Bool { pick.phoneStage == "found" || pick.newThisWeek || pick.closesThisWeek }

    static func title(_ name: String) -> String { "\(name)'s picks" }

    /// A name worth keeping: trimmed, and not empty.
    static func name(_ text: String) -> String? {
        let name = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return name.isEmpty ? nil : String(name.prefix(100))
    }
}
