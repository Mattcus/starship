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

// MARK: The workout on the phone

/// A workout in progress lives on the phone (kept across launches) and goes to the ship once, when it's finished.
nonisolated struct ActiveWorkout: Codable, Hashable, Sendable {
    var clientId = UUID().uuidString
    var dayKey: String
    var name: String
    var kind: String
    var shortened: Bool
    var startedAt: Date
    var exercises: [ActiveExercise]
    var restEnds: Date?

    nonisolated struct ActiveExercise: Codable, Hashable, Sendable, Identifiable {
        var name: String
        var restS: Int
        var stepKg: Double
        var sets: [ActiveSet]
        var id: String { name }
    }

    nonisolated struct ActiveSet: Codable, Hashable, Sendable, Identifiable {
        var setNo: Int
        var targetReps: Int
        var reps: Int
        var weightKg: Double
        var done: Bool
        var id: Int { setNo }
    }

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

    var setsDone: Int { exercises.reduce(0) { $0 + $1.sets.filter(\.done).count } }
    var setsTotal: Int { exercises.reduce(0) { $0 + $1.sets.count } }

    /// Tick a set (or untick it). Ticking starts the rest timer for that exercise.
    mutating func toggle(exercise: Int, set: Int, now: Date = .now) {
        guard exercises.indices.contains(exercise), exercises[exercise].sets.indices.contains(set) else { return }
        exercises[exercise].sets[set].done.toggle()
        if exercises[exercise].sets[set].done {
            restEnds = now.addingTimeInterval(TimeInterval(exercises[exercise].restS))
            // A change of weight carries to the sets still to come.
            let weight = exercises[exercise].sets[set].weightKg
            for later in exercises[exercise].sets.indices where later > set && !exercises[exercise].sets[later].done {
                exercises[exercise].sets[later].weightKg = weight
            }
        } else {
            restEnds = nil
        }
    }
}

enum Gym {
    static func weight(_ kilos: Double) -> String {
        if kilos == 0 { return "Bodyweight" }
        return kilos.rounded() == kilos ? "\(Int(kilos)) kg" : "\(kilos.formatted(.number.precision(.fractionLength(0...2)))) kg"
    }

    /// "8 reps", or "30 s" for a timed move like the plank.
    static func reps(_ count: Int, exercise: String) -> String {
        exercise.localizedCaseInsensitiveContains("(seconds)") ? "\(count) s" : "\(count) reps"
    }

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

    static func clock(_ seconds: Int) -> String {
        let s = max(0, seconds)
        return String(format: "%d:%02d", s / 60, s % 60)
    }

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

/// Where the workout in progress is kept on the phone.
@MainActor
enum GymSessionStore {
    private static let key = "gym.activeWorkout"

    static func load() -> ActiveWorkout? {
        guard let data = UserDefaults.standard.data(forKey: key) else { return nil }
        return try? JSONDecoder().decode(ActiveWorkout.self, from: data)
    }

    static func save(_ workout: ActiveWorkout?) {
        if let workout, let data = try? JSONEncoder().encode(workout) {
            UserDefaults.standard.set(data, forKey: key)
        } else {
            UserDefaults.standard.removeObject(forKey: key)
        }
    }
}
