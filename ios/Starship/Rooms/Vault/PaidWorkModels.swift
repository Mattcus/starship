import Foundation

// Phase 2, slice G: paid hours, the timer, commissions and freedom milestones.
// Money is whole cents; dates are "yyyy-MM-dd". Every write is queued, so all of it works offline.

/// The Vault's paid-work card.
nonisolated struct WorkState: Codable, Hashable, Sendable {
    var running: WorkLogRow?
    var weekMinutes: Int
    var unbilled: [UnbilledRow]
    var recent: [WorkLogRow]
    var paidProjects: [PaidProject]
}

nonisolated struct WorkLogRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var projectId: Int
    var project: String
    var taskId: Int?
    var mission: String?
    var minutes: Int
    var workedOn: String
    var startedAt: String?
    var running: Bool
    var rateCents: Int?
    var amountCents: Int?
    var billed: Bool
    var note: String
    var clientId: String?
}

nonisolated struct UnbilledRow: Codable, Hashable, Identifiable, Sendable {
    var projectId: Int
    var project: String
    var minutes: Int
    var hours: String
    var amountCents: Int
    var since: String
    var streamId: Int?
    var logs: Int
    var id: Int { projectId }
}

nonisolated struct PaidProject: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var kind: String
    var rateCents: Int?
}

/// A commission or fixed fee: the fee, and its deposit and milestones (each an invoice).
nonisolated struct CommissionInfo: Codable, Hashable, Identifiable, Sendable {
    var projectId: Int
    var title: String
    var kind: String
    var feeCents: Int?
    var streamId: Int?
    var stream: String?
    var paidCents: Int
    var plannedCents: Int
    var unplannedCents: Int?
    var milestones: [VaultInvoice]
    var id: Int { projectId }
}

/// Outside income (3-month average) against the replacement target, the milestones and the runway.
nonisolated struct FreedomInfo: Codable, Hashable, Sendable {
    var targetCents: Int?
    var currentCents: Int
    var percent: Int?
    var milestones: [FreedomMilestone]
    var next: FreedomNext?
    var savingsCents: Int?
    var monthlyExpensesCents: Int?
    var runwayMonths: Double?
}

nonisolated struct FreedomMilestone: Codable, Hashable, Identifiable, Sendable {
    var percent: Int
    var cents: Int?
    var reached: Bool
    var firstReachedOn: String?
    var id: Int { percent }
}

nonisolated struct FreedomNext: Codable, Hashable, Sendable {
    var percent: Int
    var toGoCents: Int
}

/// How a project (or one mission) is paid, as the project screen shows it.
nonisolated struct ProjectPay: Codable, Hashable, Sendable {
    var kind: String
    var rateCents: Int?
    var feeCents: Int?
    var streamId: Int?
    var stream: String?
    var loggedMinutes: Int
    var unbilledMinutes: Int
    var unbilledCents: Int
    var streams: [StreamChoice]
    var missions: [String: MissionPay]
    var commission: CommissionInfo?

    func forMission(_ id: Int) -> MissionPay? { missions[String(id)] }
}

nonisolated struct MissionPay: Codable, Hashable, Sendable {
    var kind: String
    var rateCents: Int?
    var feeCents: Int?
    var streamId: Int?
    var own: Bool
}

nonisolated struct StreamChoice: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
}

// MARK: The running timer, kept on the phone so it runs with no signal

nonisolated struct RunningTimer: Codable, Hashable, Sendable {
    var clientId: String
    var projectId: Int
    var taskId: Int?
    var title: String
    var startedAt: Date
}

// MARK: Writes

/// How it's paid. Every key is sent, so switching to "not paid" or clearing an amount sends explicit nulls.
nonisolated struct PayBody: Encodable, Sendable {
    var paidKind: String
    var rateCents: Int?
    var feeCents: Int?
    var streamId: Int?

    enum CodingKeys: String, CodingKey { case paidKind, rateCents, feeCents, streamId }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        try box.encode(paidKind, forKey: .paidKind)
        if let rateCents { try box.encode(rateCents, forKey: .rateCents) } else { try box.encodeNil(forKey: .rateCents) }
        if let feeCents { try box.encode(feeCents, forKey: .feeCents) } else { try box.encodeNil(forKey: .feeCents) }
        if let streamId { try box.encode(streamId, forKey: .streamId) } else { try box.encodeNil(forKey: .streamId) }
    }
}

nonisolated struct StartBody: Encodable, Sendable {
    var projectId: Int
    var taskId: Int?
    var startedAt: String
    var clientId: String
}

nonisolated struct StopBody: Encodable, Sendable {
    var clientId: String
    var endedAt: String
}

nonisolated struct NewHours: Encodable, Sendable {
    var projectId: Int
    var taskId: Int?
    var minutes: Int
    var workedOn: String
    var note = ""
    var clientId = UUID().uuidString
}

nonisolated struct NewMilestone: Encodable, Sendable {
    var title: String
    var amountCents: Int
    var dueOn: String?
    var clientId = UUID().uuidString
}

/// Savings, the target and monthly expenses. Only the keys set are sent; a `clear` sends null.
nonisolated struct FreedomBody: Encodable, Sendable {
    var savingsCents: Int??
    var targetCents: Int??
    var monthlyExpensesCents: Int??

    enum CodingKeys: String, CodingKey { case savingsCents, targetCents, monthlyExpensesCents }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        for (key, value) in [(CodingKeys.savingsCents, savingsCents), (.targetCents, targetCents), (.monthlyExpensesCents, monthlyExpensesCents)] {
            guard let value else { continue }
            if let cents = value { try box.encode(cents, forKey: key) } else { try box.encodeNil(forKey: key) }
        }
    }
}

// MARK: Words

enum PaidWork {
    static let kinds: [(key: String, label: String)] = [("", "Not paid"), ("hourly", "Hourly"), ("fixed", "Fixed fee"), ("commission", "Commission")]
    static let missionKinds: [(key: String, label: String)] = [("", "As the project"), ("hourly", "Hourly"), ("fixed", "Fixed fee")]
    static let quickMinutes = [30, 60, 90, 120, 180, 240]

    /// "1h 30m", "45 min", "2h".
    static func hours(_ minutes: Int) -> String {
        let hours = minutes / 60, rest = minutes % 60
        if hours == 0 { return "\(rest) min" }
        return rest == 0 ? "\(hours)h" : "\(hours)h \(String(format: "%02d", rest))m"
    }

    /// The running clock: "0:42:07".
    static func clock(_ seconds: TimeInterval) -> String {
        let total = max(0, Int(seconds))
        return String(format: "%d:%02d:%02d", total / 3600, total % 3600 / 60, total % 60)
    }

    /// One line on how something is paid: "$65 an hour · Aspect Visuals", "Commission · $5,000", "Not paid".
    static func summary(kind: String, rateCents: Int?, feeCents: Int?, stream: String?) -> String {
        var parts: [String] = []
        switch kind {
        case "hourly": parts.append(rateCents.map { "\(Vault.money($0)) an hour" } ?? "Hourly, rate not set")
        case "fixed": parts.append(feeCents.map { "Fixed fee · \(Vault.money($0))" } ?? "Fixed fee, not set")
        case "commission": parts.append(feeCents.map { "Commission · \(Vault.money($0))" } ?? "Commission, fee not set")
        default: return "Not paid"
        }
        if let stream { parts.append(stream) }
        return parts.joined(separator: " · ")
    }

    /// "5.0 months", "3 weeks" for under a month.
    static func runway(_ months: Double) -> String {
        if months < 1 { return "\(Int((months * 4.345).rounded())) weeks" }
        return "\(months.formatted(.number.precision(.fractionLength(0...1)))) months"
    }

    static func iso(_ date: Date) -> String { date.formatted(.iso8601) }
}

extension FreedomInfo {
    /// The newest milestone reached that the phone hasn't celebrated yet.
    func uncelebrated(_ seen: Set<Int>) -> FreedomMilestone? {
        milestones.filter { $0.firstReachedOn != nil && !seen.contains($0.percent) }.max { $0.percent < $1.percent }
    }
}
