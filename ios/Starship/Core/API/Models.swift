import Foundation

// Shapes of the /api/v2 responses. Decoded with snake_case → camelCase.
// Optional fields keep the app working when the server adds or drops something.

nonisolated struct CrewInfo: Codable, Hashable, Sendable {
    let id: Int
    let name: String
    let role: String
    let seat: String?
    let color: String?
    var avatarSpec: AvatarSpec? = nil  // the crew member's look, from the avatar builder
}

/// A short fact shown floating inside a room's window on the carousel.
nonisolated struct Highlight: Codable, Hashable, Sendable {
    let label: String
    let value: String
    let symbol: String?
    let progress: Int?
    let cents: Int?
}

nonisolated struct Glance: Codable, Hashable, Sendable {
    let line: String
    let detail: String?
    let badge: Int
    let highlights: [Highlight]?
}

nonisolated struct RoomTheme: Codable, Hashable, Sendable {
    let colour: String?
    let art: String?
}

nonisolated enum RoomState: String, Codable, CaseIterable, Sendable {
    case on, dimmed, off

    var label: String {
        switch self {
        case .on: "On"
        case .dimmed: "Dimmed"
        case .off: "Off"
        }
    }
}

nonisolated struct RoomSummary: Codable, Hashable, Identifiable, Sendable {
    let key: String
    var name: String
    var position: Int
    var state: RoomState
    let crewSeat: String?
    let crew: CrewInfo?
    let theme: RoomTheme?
    let setupStatus: String?
    let glance: Glance?
    var note: RoomNote? = nil  // the crew member's latest word, shown as a speech bubble in the room
    var decor: [RoomDecor]? = nil  // Phase 5 slice I: decorations he's placed here, from the trophy room

    var id: String { key }
}

nonisolated struct RoomNote: Codable, Hashable, Sendable {
    let text: String
    let at: Date?
}

/// What's on right now: at work, at an event, free time and so on. `until` is when it ends.
nonisolated struct NowStrip: Codable, Hashable, Sendable {
    let mode: String
    let headline: String
    let until: String?
}

nonisolated struct CarouselResponse: Codable, Sendable {
    var rooms: [RoomSummary]
    var now: NowStrip?
    var context: DayContext?
    var calm: CalmState?  // Phase 4: calm mode is on
}

// MARK: Bridge

nonisolated struct NowItem: Codable, Hashable, Sendable {
    let kind: String?
    let label: String?
    let title: String
    let quest: String?
    let detail: String?
    let missionId: Int?
    var questId: Int? = nil
    /// Phase 2 slice G: the mission is paid by the hour, so "Doing it" starts the timer.
    var timer: Bool? = nil
}

nonisolated struct NextEvent: Codable, Hashable, Sendable {
    let title: String
    let when: String?
}

nonisolated struct NowContext: Codable, Hashable, Sendable {
    let mode: String
    let headline: String
    let primary: NowItem?
    let secondary: NowItem?
    let nextEvent: NextEvent?
}

nonisolated struct Commitment: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let forDate: String
    let status: String
}

nonisolated struct GoalHighlight: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let area: String?
    let progressPercent: Int?
    let room: String?
}

nonisolated struct CrewNote: Codable, Hashable, Sendable {
    let speaker: String
    let role: String?
    let message: String
}

nonisolated struct CrewActivity: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let message: String
    let member: CrewInfo?
}

nonisolated struct BridgeResponse: Codable, Hashable, Sendable {
    let date: String
    var context: DayContext?
    let now: NowContext
    let freeMinutesToday: Int?
    let commitments: [Commitment]
    let goals: [GoalHighlight]
    let crewNotes: [CrewNote]
    let crewActivity: [CrewActivity]
    let approvalsPending: Int
    // Phase 1 slice B. Optional, so a Bridge cached by an older build still opens.
    var topThree: [TopItem]?
    var upNext: [UpNextItem]?
    var brief: MorningBrief?
    var inbox: [InboxEntry]?
    var inboxOpen: Int?
    var projects: [ProjectRef]?
    // Phase 1 slice F: habits and the routine that fit this part of the day.
    var habits: BridgeHabits?
    // Phase 2 slice G: the freedom milestones, shown in place of the income goal.
    var freedom: FreedomInfo?
    // Phase 3 slice E: today's outfit on the Now card in the morning.
    var outfit: BridgeOutfit?
    // Phase 4 slice A: calm mode is on (the crew are quiet until then).
    var calm: CalmState?
    // Phase 5 slice I: the trophy room button.
    var trophies: BridgeTrophies?
    // Catch-up slice B: the evening wrap (from 7 pm) and Sunday planning.
    var evening: EveningWrap?
    var weekPlan: WeekPlanLine?
}

/// One of the Bridge's top three: what to do now, scored by rules on the server.
nonisolated struct TopItem: Codable, Hashable, Identifiable, Sendable {
    let key: String
    let kind: String
    let track: String
    let title: String
    let detail: String?
    let room: String?
    let missionId: Int?
    let questId: Int?
    let commitmentId: Int?
    let inboxId: Int?
    var opportunityId: Int? = nil
    var invoiceId: Int? = nil
    var why: String? = nil  // "Day off: creative work boosted · your hero quest's next step" (catch-up A); hidden until asked
    var id: String { key }
}

/// A kind of Bridge suggestion that "not relevant" quietened on a kind of day (catch-up A).
nonisolated struct QuietenedKind: Codable, Hashable, Identifiable, Sendable {
    let key: String
    let kind: String
    let dayType: String
    let label: String
    var id: String { key }
}

nonisolated struct UpNextItem: Codable, Hashable, Identifiable, Sendable {
    let missionId: Int
    let title: String
    let quest: String
    let detail: String?
    let room: String?
    var id: Int { missionId }
}

nonisolated struct BriefEvent: Codable, Hashable, Sendable {
    let title: String
    let startAt: Date?
}

nonisolated struct MorningBrief: Codable, Hashable, Sendable {
    let date: String
    let summary: String
    let crewNotes: [CrewNote]
    let eventsToday: [BriefEvent]
}

nonisolated struct InboxEntry: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let text: String
    var status: String
    var room: String
    let project: String?
    let createdAt: Date?
}

nonisolated struct ProjectRef: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
}

/// What the phone sends; also read back from the offline queue to show captures that haven't gone yet.
nonisolated struct CaptureBody: Codable, Sendable {
    let text: String
    let clientId: String
}

nonisolated struct SuggestionAnswer: Codable, Sendable {
    let key: String
    let kind: String
    let response: String
    let missionId: Int?
    let commitmentId: Int?
    let inboxId: Int?
    var opportunityId: Int? = nil
    var invoiceId: Int? = nil
    var questId: Int? = nil
}

// MARK: Day context (what kind of day, what part of it, which tracks are awake)

nonisolated struct DayTypeInfo: Codable, Hashable, Sendable {
    var key: String
    var label: String
    var source: String   // calendar or override
    var reason: String
}

nonisolated struct DaySegment: Codable, Hashable, Sendable {
    let key: String
    let label: String
    let start: Date
    let end: Date
}

nonisolated struct DayOverrideOption: Codable, Hashable, Identifiable, Sendable {
    let key: String
    let label: String
    var active: Bool
    var id: String { key }
}

nonisolated struct DayContext: Codable, Hashable, Sendable {
    let date: String
    var dayType: DayTypeInfo
    let segment: DaySegment?
    let nextSegment: DaySegment?
    let quiet: Bool
    let tracks: [String: String]
    var overrides: [DayOverrideOption]

    /// Only today's context describes now; a cached one from yesterday doesn't.
    func isToday(at date: Date = .now) -> Bool {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Australia/Melbourne") ?? .current
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        return self.date == String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

    /// The segment that holds `date`, if the cached one is still current.
    func segment(at date: Date) -> DaySegment? {
        guard let segment, segment.start <= date, date < segment.end else {
            if let nextSegment, nextSegment.start <= date, date < nextSegment.end { return nextSegment }
            return nil
        }
        return segment
    }

    /// Shows a one-tap choice straight away, before the server answers.
    mutating func choose(_ option: DayOverrideOption?) {
        for index in overrides.indices { overrides[index].active = overrides[index].key == option?.key }
        if let option {
            dayType = DayTypeInfo(key: option.key, label: option.label, source: "override", reason: "You said: \(option.label)")
        } else {
            dayType.source = "calendar"
            dayType.reason = "Back to the calendar"
        }
    }
}

nonisolated struct DayTypeChange: Codable, Sendable {
    let dayType: String?
    let forDate: String
}

// MARK: Crew chat

nonisolated struct CrewConversation: Codable, Hashable, Identifiable, Sendable {
    let key: String          // "main" or the crew member's id
    let title: String
    let member: CrewInfo?
    let unread: Int
    let lastMessage: String?
    let lastAt: Date?
    var id: String { key }
}

nonisolated struct Proposal: Codable, Hashable, Sendable {
    let tool: String?
    let title: String?
    let lines: [String]?
    let status: String
    let pending: Bool
}

nonisolated struct ChatLine: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let role: String
    let speaker: String
    let content: String
    let kind: String?
    let createdAt: Date?
    var approval: Proposal?
    var isMine: Bool { role == "user" }
}

nonisolated struct ChatPage: Codable, Hashable, Sendable {
    var messages: [ChatLine]
    let hasMore: Bool
    var name: String? = nil  // who the thread is with, so an empty chat still has a title
}

nonisolated struct ChatSend: Codable, Sendable {
    let content: String
    let clientId: String
}

// MARK: Room modules

nonisolated struct QuestCard: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let status: String
    let questType: String?
    let progressInside: Int?
    let missionsOpen: Int?
}

nonisolated struct Mission: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    var status: String
    let dueDate: String?
    let questId: Int
    let questTitle: String?
}

nonisolated struct CalendarItem: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let calendar: String?
    let color: String?
    let startAt: Date
    let endAt: Date
    let allDay: Bool
}

nonisolated struct EventsModule: Codable, Hashable, Sendable {
    let today: [CalendarItem]
    let tomorrow: [CalendarItem]
}

nonisolated struct QuestEarning: Codable, Hashable, Sendable {
    let title: String
    let yearCents: Int?
}

nonisolated struct Owed: Codable, Hashable, Sendable {
    let cents: Int
    let count: Int
    let overdueCents: Int
}

nonisolated struct MoneyTally: Codable, Hashable, Sendable {
    let totalCents: Int
    let thisMonthCents: Int
    let averageCents: Int
    let byQuest: [QuestEarning]?
    let owed: Owed?
}

nonisolated struct OpportunityCard: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let organisation: String?
    let stage: String?
    let deadline: String?
    let nextAction: String?
    let priority: Int?
}

nonisolated struct SetupModule: Codable, Hashable, Sendable {
    let title: String
    let detail: String
}

nonisolated enum RoomModule: Hashable, Identifiable, Sendable {
    case bridge(BridgeResponse)
    case quests([QuestCard])
    case missions([Mission])
    case events(EventsModule)
    case money(MoneyTally)
    case opportunities([OpportunityCard])
    case setup(SetupModule)

    var id: String {
        switch self {
        case .bridge: "bridge"
        case .quests: "quests"
        case .missions: "missions"
        case .events: "events"
        case .money: "money_tally"
        case .opportunities: "opportunities"
        case .setup: "setup"
        }
    }
}

nonisolated struct RoomDetail: Decodable, Sendable {
    let key: String
    let name: String
    let state: RoomState
    let crew: CrewInfo?
    let theme: RoomTheme?
    var modules: [RoomModule]
    /// Studio only: "nothing scheduled today, why not work on…" on a creative day.
    let nudge: StudioNudge?

    private enum CodingKeys: String, CodingKey { case key, name, state, crew, theme, modules, nudge }
    private enum ModuleKeys: String, CodingKey { case id, data }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        key = try container.decode(String.self, forKey: .key)
        name = try container.decode(String.self, forKey: .name)
        state = try container.decode(RoomState.self, forKey: .state)
        crew = try container.decodeIfPresent(CrewInfo.self, forKey: .crew)
        theme = try container.decodeIfPresent(RoomTheme.self, forKey: .theme)
        nudge = try? container.decodeIfPresent(StudioNudge.self, forKey: .nudge)
        var list = try container.nestedUnkeyedContainer(forKey: .modules)
        var modules: [RoomModule] = []
        while !list.isAtEnd {
            let module = try list.nestedContainer(keyedBy: ModuleKeys.self)
            switch try module.decode(String.self, forKey: .id) {
            case "bridge": modules.append(.bridge(try module.decode(BridgeResponse.self, forKey: .data)))
            case "quests": modules.append(.quests(try module.decode([QuestCard].self, forKey: .data)))
            case "missions": modules.append(.missions(try module.decode([Mission].self, forKey: .data)))
            case "events": modules.append(.events(try module.decode(EventsModule.self, forKey: .data)))
            case "money_tally": modules.append(.money(try module.decode(MoneyTally.self, forKey: .data)))
            case "opportunities": modules.append(.opportunities(try module.decode([OpportunityCard].self, forKey: .data)))
            default:
                let setup = try? module.decode(SetupModule.self, forKey: .data)
                modules.append(.setup(setup ?? SetupModule(title: "Set up this room", detail: "Coming soon")))
            }
        }
        self.modules = modules
    }
}

// MARK: Pairing

nonisolated struct PairedDevice: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let name: String
    let createdAt: Date
    let lastSeenAt: Date?
    let revoked: Bool
    let thisDevice: Bool
}

nonisolated struct PairResponse: Codable, Sendable {
    let token: String
    let device: PairedDevice
}

// MARK: Navigation

/// The calendar for a run of days, from /api/v2/navigation.
nonisolated struct AgendaResponse: Codable, Sendable {
    let start: String
    var days: [AgendaDay]
    var ghostsWaiting: Int
    let calendar: CalendarState?
}

nonisolated struct CalendarState: Codable, Hashable, Sendable {
    let configured: Bool
    let lastSyncedAt: Date?
}

nonisolated struct AgendaDayType: Codable, Hashable, Sendable {
    let key: String
    let label: String
    let reason: String?
}

nonisolated struct AgendaDay: Codable, Hashable, Identifiable, Sendable {
    let date: String
    let dayType: AgendaDayType
    let segments: [DaySegment]
    var events: [AgendaEvent]
    var blocks: [GhostBlock]
    var id: String { date }

    var timedEvents: [AgendaEvent] { events.filter { !$0.allDay } }
    var allDayEvents: [AgendaEvent] { events.filter(\.allDay) }
}

nonisolated struct AgendaEvent: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let startAt: Date
    let endAt: Date
    let allDay: Bool
    let calendar: String
    let color: String?
    let role: String
    let room: String
    let track: String
    let projectId: Int?
    let project: String?
    let important: Bool
}

/// A suggested work block: shown faded until Marcus accepts, moves or skips it.
nonisolated struct GhostBlock: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    var startAt: Date
    var endAt: Date
    var status: String
    let reason: String?
    let createdBy: String?
    let projectId: Int?
    let project: String?
    let taskId: Int?
    let room: String
    let track: String
}

nonisolated struct EventDetail: Codable, Hashable, Sendable {
    let id: Int
    let title: String
    let startAt: Date
    let endAt: Date
    let allDay: Bool
    let calendar: String
    let role: String
    let room: String
    let track: String
    let projectId: Int?
    let project: String?
    let important: Bool
    let description: String?
    let prep: [String]
}

nonisolated struct PlanResult: Codable, Sendable {
    let created: Int
    let unplaced: Int
    let heldBack: Int
    let freeHours: Double
    let calendarFresh: Bool
}

nonisolated struct BlockMove: Codable, Sendable {
    let startAt: Date
}

// MARK: Studio (slice E)

nonisolated struct ProjectDetail: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let description: String?
    let notes: String?
    let status: String
    let progress: Int?
    let deadline: String?
    let priority: String?
    let questType: String?
    let room: String
    let track: String
    let keyInfo: [KeyInfo]
    var nextActions: [NextAction]
    var missionsOpen: Int
    var missionsDone: Int
    var missions: [MissionDetail]
    // Phase 2 slice G: how it's paid, its time and, for a commission, its milestones.
    var pay: ProjectPay?
}

nonisolated struct KeyInfo: Codable, Hashable, Sendable {
    let label: String
    let value: String
}

nonisolated struct NextAction: Codable, Hashable, Sendable {
    let missionId: Int
    let title: String
    let mission: String
    let dueDate: String?
}

nonisolated struct MissionDetail: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var status: String
    let kind: String?
    var description: String?
    var dueDate: String?
    let estimateMinutes: Int?
    var position: Int?
    var steps: [StepRow]

    var isDone: Bool { status == "done" }
    /// Added on the phone and not yet on the ship: its id is a stand-in.
    var isLocal: Bool { id < 0 }
}

nonisolated struct StepRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var done: Bool
    var position: Int?

    var isLocal: Bool { id < 0 }
}

nonisolated struct StudioNudge: Codable, Hashable, Sendable {
    let title: String
    let quest: String
    let projectId: Int
    let missionId: Int?
    let mission: String
    let nextStep: String
    let message: String
    let freeMinutes: Int?
}

/// What can change on a mission from the phone. Nil fields are left alone.
nonisolated struct MissionEdit: Codable, Hashable, Sendable {
    var title: String?
    var status: String?
    var dueDate: String?
    var clearDueDate: Bool?
}

// MARK: Habits, routines and search (slice F)

nonisolated struct HabitRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var cadence: String
    var timeSegment: String
    var room: String?
    var active: Bool
    var streak: Int
    var bestStreak: Int
    var doneToday: Bool
    var dueToday: Bool
    var scheduledToday: Bool
    var fitsNow: Bool
    var week: [Bool]

    var isLocal: Bool { id < 0 }

    /// Tick or untick today on the phone before the ship confirms it.
    mutating func setToday(_ done: Bool) {
        guard done != doneToday else { return }
        doneToday = done
        streak = max(0, streak + (done ? 1 : -1))
        bestStreak = max(bestStreak, streak)
        if !week.isEmpty { week[week.count - 1] = done }
        if cadence == "daily" || cadence == "weekdays" { dueToday = !done }
    }
}

nonisolated struct RoutineStep: Codable, Hashable, Sendable {
    var title: String
    var minutes: Int
}

nonisolated struct RoutineRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var cadence: String
    var timeSegment: String
    var room: String?
    var active: Bool
    var steps: [RoutineStep]
    var minutes: Int
    var streak: Int
    var bestStreak: Int
    var doneToday: Bool
    var dueToday: Bool
    var scheduledToday: Bool
    var fitsNow: Bool

    var isLocal: Bool { id < 0 }
}

nonisolated struct HabitBoard: Codable, Hashable, Sendable {
    let date: String
    let slot: String?
    var habits: [HabitRow]
    var routines: [RoutineRow]
}

nonisolated struct BridgeHabits: Codable, Hashable, Sendable {
    let slot: String?
    var habits: [HabitRow]
    let laterToday: Int
    var routine: RoutineRow?
}

/// A new habit or routine, or changes to one. Nil fields are left alone.
nonisolated struct HabitEdit: Codable, Hashable, Sendable {
    var title: String?
    var cadence: String?
    var timeSegment: String?
    var active: Bool?
    var steps: [RoutineStep]?
    var clientId: String?
}

nonisolated struct SearchResponse: Codable, Hashable, Sendable {
    let query: String
    let groups: [SearchGroup]
}

nonisolated struct SearchGroup: Codable, Hashable, Identifiable, Sendable {
    let key: String
    let title: String
    let results: [SearchHit]
    var id: String { key }
}

nonisolated struct SearchHit: Codable, Hashable, Identifiable, Sendable {
    let kind: String
    let id: Int
    let title: String
    let detail: String
    let route: String?
    var key: String { "\(kind)-\(id)" }
}
