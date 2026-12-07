import Foundation

/// The Gym (Phase 4, slice F), from /api/v2/gym.
nonisolated struct GymScreen: Codable, Sendable {
    var date: String
    var plan: TrainingPlanRecord?
    var next: NextWorkout?
    var week: GymWeek
    var recent: [WorkoutSummary]
    var places: [GymChoice]
    var kjToday: Int
    var weightKg: Double
    var build: BuildTracker?  // slice G; an older cache has none
}

nonisolated struct GymChoice: Codable, Hashable, Sendable {
    let key: String
    let label: String
}

nonisolated struct TrainingPlanRecord: Codable, Hashable, Sendable {
    let id: Int
    let name: String
    let goal: String
    let daysPerWeek: Int
    let place: String
    let placeLabel: String
    let injuries: String
    let writtenBy: String
    let days: [PlanDayRecord]
}

nonisolated struct PlanDayRecord: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let name: String
    let kind: String
    let minutes: Int
    let outdoor: Bool
    let distanceKm: Double
    let exercises: [PlanExercise]
    var id: String { key }
}

nonisolated struct PlanExercise: Codable, Hashable, Sendable {
    let name: String
    let sets: Int
    let reps: Int
    let weightKg: Double
    let stepKg: Double
    let restS: Int
}

nonisolated struct NextWorkout: Codable, Hashable, Sendable {
    let key: String
    let name: String
    let kind: String
    let minutes: Int
    let outdoor: Bool
    let distanceKm: Double
    let fit: WorkoutFit
    let exercises: [SessionExercise]
}

/// Today's call by plain rules: go, shorten, rest, done or skipped, and when.
nonisolated struct WorkoutFit: Codable, Hashable, Sendable {
    let status: String
    let words: String
    let minutes: Int
    let slot: FreeSlot?
    let weather: String
    let doneThisWeek: Int
    let target: Int
}

nonisolated struct FreeSlot: Codable, Hashable, Sendable {
    let start: String
    let end: String
}

nonisolated struct SessionExercise: Codable, Hashable, Sendable, Identifiable {
    let name: String
    let sets: Int
    let reps: Int
    let weightKg: Double
    let stepKg: Double
    let restS: Int
    let change: String  // start, same, up or down
    let why: String
    let setList: [PlannedSet]
    var id: String { name }
}

nonisolated struct PlannedSet: Codable, Hashable, Sendable {
    let setNo: Int
    let reps: Int
    let weightKg: Double
}

nonisolated struct GymWeek: Codable, Hashable, Sendable {
    var done: Int
    let target: Int
    var days: [GymWeekDay]
}

nonisolated struct GymWeekDay: Codable, Hashable, Sendable, Identifiable {
    let day: String
    let label: String
    var done: Bool
    var id: String { day }
}

nonisolated struct WorkoutSummary: Codable, Hashable, Sendable, Identifiable {
    let id: Int
    let day: String
    let name: String
    let kind: String
    let status: String
    let shortened: Bool
    let minutes: Int
    let kj: Int
    let setsDone: Int
    let exercises: [String]
    let top: [TopLift]
}

nonisolated struct TopLift: Codable, Hashable, Sendable {
    let exercise: String
    let weightKg: Double
}

// MARK: Starting a workout from the plan (the model itself is in Shared/WorkoutCore.swift, used by the Watch too)

extension ActiveWorkout {
    init(from next: NextWorkout, now: Date = .now) {
        dayKey = next.key
        name = next.name
        kind = next.kind
        shortened = next.fit.status == "shorten"
        startedAt = now
        exercises = next.exercises.map { item in
            ActiveExercise(name: item.name, restS: item.restS, stepKg: item.stepKg,
                           sets: item.setList.map { ActiveSet(setNo: $0.setNo, targetReps: $0.reps, reps: $0.reps, weightKg: $0.weightKg, done: false) })
        }
    }
}

enum Gym {
    static func weight(_ kilos: Double) -> String { WorkoutFormat.weight(kilos) }

    static func reps(_ count: Int, exercise: String) -> String { WorkoutFormat.reps(count, exercise: exercise) }

    static func changeSymbol(_ change: String) -> String? {
        switch change { case "up": "arrow.up.circle.fill"; case "down": "arrow.down.circle.fill"; default: nil }
    }

    static func statusSymbol(_ status: String) -> String {
        switch status {
        case "done": "checkmark.seal.fill"
        case "rest": "bed.double.fill"
        case "skipped": "forward.fill"
        case "shorten": "hourglass"
        default: "figure.strengthtraining.traditional"
        }
    }

    static func clock(_ seconds: Int) -> String { WorkoutFormat.clock(seconds) }

    static func time(_ iso: String, calendar: Calendar = .melbourne) -> String {
        guard let date = ISO8601DateFormatter.flexible(iso) else { return "" }
        let format = Date.FormatStyle(date: .omitted, time: .shortened).locale(Locale(identifier: "en_AU"))
        var style = format
        style.timeZone = calendar.timeZone
        return date.formatted(style)
    }

    /// Mark today done in the cached week straight away.
    static func logged(_ workout: ActiveWorkout, today: String, in screen: inout GymScreen) {
        if let index = screen.week.days.firstIndex(where: { $0.day == today }), !screen.week.days[index].done {
            screen.week.days[index].done = true
            screen.week.done += 1
        }
    }
}
