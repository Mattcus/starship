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
    // The plan editor; an older cache has none of these
    var locations: [GymPlaceRecord]?
    var equipment: [GymChoice]?
    var patterns: [GymChoice]?
    var library: [LibraryExercise]?
}

/// Somewhere he trains, and what it has.
nonisolated struct GymPlaceRecord: Codable, Hashable, Sendable, Identifiable {
    var key: String
    var name: String
    var kind: String
    var equipment: [String]
    var equipmentLabels: [String]
    var today: Bool
    var inPlan: Bool
    var id: String { key }
}

/// One exercise in the library, with the movement pattern and the kit it needs.
nonisolated struct LibraryExercise: Codable, Hashable, Sendable, Identifiable {
    let name: String
    let pattern: String
    let patternLabel: String
    let needs: [String]
    let weightKg: Double
    let stepKg: Double
    let sets: Int
    let reps: Int
    let restS: Int
    var id: String { name }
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
    var place: String?  // its own place, if not the plan's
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
    var place: NextPlace?
    var swaps: [String]?
    let exercises: [SessionExercise]
}

/// Where today's workout happens: his pick for today, or the plan's.
nonisolated struct NextPlace: Codable, Hashable, Sendable {
    let key: String
    let name: String
    let picked: Bool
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

// MARK: The plan editor: a draft he changes on the phone, sent whole when he saves

nonisolated struct PlanDraft: Codable, Equatable, Sendable {
    var name: String
    var goal: String
    var daysPerWeek: Int
    var place: String
    var injuries: String
    var days: [DayDraft]

    init(_ plan: TrainingPlanRecord) {
        name = plan.name
        goal = plan.goal
        daysPerWeek = plan.daysPerWeek
        place = plan.place
        injuries = plan.injuries
        days = plan.days.map(DayDraft.init)
    }

    /// The next free day letter.
    var freeKey: String {
        let used = Set(days.map(\.key))
        return "ABCDEFGHIJKLMNOPQRSTUVWXYZ".map(String.init).first { !used.contains($0) } ?? "Z"
    }

    mutating func addDay(run: Bool) {
        let key = freeKey
        days.append(run
            ? DayDraft(key: key, name: "Easy run", kind: "run", minutes: 30, outdoor: true, distanceKm: 4, place: "", exercises: [])
            : DayDraft(key: key, name: "Day \(key)", kind: "strength", minutes: 45, outdoor: false, distanceKm: 0, place: "", exercises: []))
    }

    /// What's wrong before saving, in plain words, or nil.
    var problem: String? {
        if days.isEmpty { return "Add at least one day." }
        if let empty = days.first(where: { $0.kind == "strength" && $0.exercises.isEmpty }) { return "\(empty.name) needs an exercise." }
        return nil
    }

    /// The cached plan, so the Gym shows the change straight away (the ship's copy replaces it).
    func record(id: Int, placeLabel: String, writtenBy: String) -> TrainingPlanRecord {
        TrainingPlanRecord(id: id, name: name, goal: goal, daysPerWeek: daysPerWeek, place: place, placeLabel: placeLabel,
                           injuries: injuries, writtenBy: writtenBy,
                           days: days.map { day in
                               PlanDayRecord(key: day.key, name: day.name, kind: day.kind, minutes: day.minutes, outdoor: day.outdoor,
                                             distanceKm: day.distanceKm, place: day.place,
                                             exercises: day.exercises.map {
                                                 PlanExercise(name: $0.name, sets: $0.sets, reps: $0.reps, weightKg: $0.weightKg, stepKg: $0.stepKg, restS: $0.restS)
                                             })
                           })
    }
}

nonisolated struct DayDraft: Codable, Equatable, Sendable, Identifiable {
    var key: String
    var name: String
    var kind: String
    var minutes: Int
    var outdoor: Bool
    var distanceKm: Double
    var place: String  // empty: the plan's place
    var exercises: [ExerciseDraft]
    var id: String { key }

    init(key: String, name: String, kind: String, minutes: Int, outdoor: Bool, distanceKm: Double, place: String, exercises: [ExerciseDraft]) {
        self.key = key; self.name = name; self.kind = kind; self.minutes = minutes; self.outdoor = outdoor
        self.distanceKm = distanceKm; self.place = place; self.exercises = exercises
    }

    init(_ day: PlanDayRecord) {
        self.init(key: day.key, name: day.name, kind: day.kind, minutes: day.minutes, outdoor: day.outdoor, distanceKm: day.distanceKm,
                  place: day.place ?? "", exercises: day.exercises.map(ExerciseDraft.init))
    }

    var summary: String {
        kind == "run" ? "\(minutes) min run" : exercises.isEmpty ? "No exercises yet" : exercises.map(\.name).joined(separator: ", ")
    }
}

nonisolated struct ExerciseDraft: Codable, Equatable, Sendable, Identifiable {
    var id = UUID()
    var name: String
    var sets: Int
    var reps: Int
    var weightKg: Double
    var stepKg: Double
    var restS: Int

    enum CodingKeys: String, CodingKey { case name, sets, reps, weightKg, stepKg, restS }

    init(name: String, sets: Int, reps: Int, weightKg: Double, stepKg: Double, restS: Int) {
        self.name = name; self.sets = sets; self.reps = reps; self.weightKg = weightKg; self.stepKg = stepKg; self.restS = restS
    }

    init(_ item: PlanExercise) {
        self.init(name: item.name, sets: item.sets, reps: item.reps, weightKg: item.weightKg, stepKg: item.stepKg, restS: item.restS)
    }

    init(_ item: LibraryExercise) {
        self.init(name: item.name, sets: item.sets, reps: item.reps, weightKg: item.weightKg, stepKg: item.stepKg, restS: item.restS)
    }

    /// Swap for another exercise: his sets, reps and rest stay; the weight follows the new kit.
    mutating func swap(to item: LibraryExercise) {
        if (weightKg > 0) != (item.weightKg > 0) {  // bodyweight reps differ from loaded ones
            reps = item.reps
            restS = item.restS
        }
        name = item.name
        weightKg = item.weightKg
        stepKg = item.stepKg
    }
}

/// Plain rules the editor shares with the ship: what fits a place, and what to swap to.
enum GymKit {
    static func fits(_ item: LibraryExercise, _ equipment: [String]) -> Bool { Set(item.needs).isSubset(of: Set(equipment)) }

    static func equipment(for key: String, in places: [GymPlaceRecord]) -> [String]? {
        places.first { $0.key == key }?.equipment
    }

    /// Others in the same pattern that fit, for "Swap for".
    static func alternatives(to name: String, in library: [LibraryExercise], equipment: [String]?) -> [LibraryExercise] {
        guard let known = library.first(where: { $0.name.lowercased() == name.lowercased() }) else { return [] }
        return library.filter { item in
            item.pattern == known.pattern && item.name != known.name && (equipment.map { fits(item, $0) } ?? true)
        }
    }

    /// What's missing for this exercise at this place, in plain words ("Needs a barbell and plates"), or nil.
    static func missing(_ name: String, in library: [LibraryExercise], equipment: [String]?, labels: [GymChoice]) -> String? {
        guard let equipment, let known = library.first(where: { $0.name.lowercased() == name.lowercased() }) else { return nil }
        let lacking = known.needs.filter { !equipment.contains($0) }
        guard !lacking.isEmpty else { return nil }
        let words = lacking.map { key in labels.first { $0.key == key }?.label.lowercased() ?? key }
        return "Needs " + words.joined(separator: " and ")
    }

    /// The load for a library exercise in a list: its starting weight, a band, or bodyweight.
    static func load(_ item: LibraryExercise) -> String {
        item.weightKg > 0 ? Gym.weight(item.weightKg) : item.needs.contains("bands") ? "Band" : "Bodyweight"
    }

    static func newPlaceKey() -> String { "p-" + UUID().uuidString.prefix(8).lowercased() }
}
