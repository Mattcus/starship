import Foundation

// MARK: Catch-up slice B: the evening wrap and Sunday planning

/// The Bridge's evening card (from 7 pm): what got done, tomorrow at a glance, and a wind-down line.
nonisolated struct EveningWrap: Codable, Hashable, Sendable {
    let date: String
    let done: [EveningDone]
    let doneCount: Int
    let tomorrow: Tomorrow
    let windDown: String

    struct Tomorrow: Codable, Hashable, Sendable {
        let date: String
        let dayType: DayTypeLabel
        let firstEvent: FirstEvent?
        let top: TopMission?
    }

    struct DayTypeLabel: Codable, Hashable, Sendable {
        let key: String
        let label: String
    }

    struct FirstEvent: Codable, Hashable, Sendable {
        let title: String
        let startAt: Date
    }

    struct TopMission: Codable, Hashable, Sendable {
        let title: String
        let quest: String?
        let missionId: Int?
    }
}

nonisolated struct EveningDone: Codable, Hashable, Identifiable, Sendable {
    let title: String
    let detail: String?
    let symbol: String
    let kind: String
    var id: String { kind + title }
}

/// On the Bridge: the Sunday offer to plan the week, and this week's focus goals.
nonisolated struct WeekPlanLine: Codable, Hashable, Sendable {
    let weekStart: String
    let offer: Bool
    let locked: Bool
    let focus: [String]
    let navigator: String?
}

/// GET /api/v2/week-plan: everything Sunday planning needs, in one request.
nonisolated struct WeekPlanScreen: Codable, Hashable, Sendable {
    let weekStart: String
    let label: String
    let navigator: Navigator?
    let lookBack: LookBack
    let goals: [PlanGoal]
    var blocks: [GhostBlock]
    let comingUp: [ComingUp]
    let scout: [ScoutPick]
    var plan: WeekPlanState

    struct Navigator: Codable, Hashable, Sendable {
        let id: Int
        let name: String
    }

    struct LookBack: Codable, Hashable, Sendable {
        let wins: [Win]
        let winCount: Int
        let slipped: [Slipped]
        let slippedCount: Int
        let energy: Int?
    }

    struct Win: Codable, Hashable, Identifiable, Sendable {
        let title: String
        let detail: String?
        let symbol: String
        var id: String { title + (detail ?? "") }
    }

    struct Slipped: Codable, Hashable, Identifiable, Sendable {
        let title: String
        let detail: String?
        let due: String
        var id: String { title + due }
    }

    struct PlanGoal: Codable, Hashable, Identifiable, Sendable {
        let id: Int
        let title: String
        let area: String
        let why: String?
    }

    struct ComingUp: Codable, Hashable, Identifiable, Sendable {
        let kind: String
        let title: String
        let detail: String?
        let date: String
        let at: Date?
        let symbol: String
        var id: String { kind + date + title }
    }

    struct ScoutPick: Codable, Hashable, Identifiable, Sendable {
        let id: Int?
        let title: String
        let detail: String?
        let closesThisWeek: Bool
    }
}

nonisolated struct WeekPlanState: Codable, Hashable, Sendable {
    let weekStart: String
    var focusGoalIds: [Int]
    var energy: Int?
    var lockedAt: Date?
}

nonisolated struct WeekPlanChange: Codable, Sendable {
    let weekStart: String
    var focusGoalIds: [Int]? = nil
    var energy: Int? = nil
    var clearEnergy: Bool = false
}
