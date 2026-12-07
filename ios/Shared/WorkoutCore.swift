import Foundation

/// The workout in progress (Phase 4, slices F and H). Shared by the iPhone app and the Watch app, so both tick the
/// same sets. It lives on the device (kept across launches) and goes to the ship once, when it's finished.
nonisolated struct ActiveWorkout: Codable, Hashable, Sendable {
    var clientId = UUID().uuidString
    var dayKey: String
    var name: String
    var kind: String
    var shortened: Bool
    var startedAt: Date
    var exercises: [ActiveExercise]
    var restEnds: Date?
    /// When it last changed, on either device. The newer copy wins when phone and Watch catch up.
    var updatedAt: Date?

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

    var setsDone: Int { exercises.reduce(0) { $0 + $1.sets.filter(\.done).count } }
    var setsTotal: Int { exercises.reduce(0) { $0 + $1.sets.count } }
    var allDone: Bool { setsTotal > 0 && setsDone == setsTotal }

    /// The next set still to do, in order: (exercise index, set index).
    var current: (exercise: Int, set: Int)? {
        for (e, item) in exercises.enumerated() {
            if let s = item.sets.firstIndex(where: { !$0.done }) { return (e, s) }
        }
        return nil
    }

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
        updatedAt = now
    }

    /// Nudge the weight of a set by the exercise's step (2.5 kg if it has none). Never below zero.
    mutating func nudgeWeight(exercise: Int, set: Int, up: Bool, now: Date = .now) {
        guard exercises.indices.contains(exercise), exercises[exercise].sets.indices.contains(set) else { return }
        let step = exercises[exercise].stepKg > 0 ? exercises[exercise].stepKg : 2.5
        let weight = exercises[exercise].sets[set].weightKg + (up ? step : -step)
        exercises[exercise].sets[set].weightKg = max(0, weight)
        updatedAt = now
    }

    mutating func nudgeReps(exercise: Int, set: Int, up: Bool, now: Date = .now) {
        guard exercises.indices.contains(exercise), exercises[exercise].sets.indices.contains(set) else { return }
        exercises[exercise].sets[set].reps = max(0, exercises[exercise].sets[set].reps + (up ? 1 : -1))
        updatedAt = now
    }

    /// Whether this copy should replace `other` when the two devices catch up.
    func isNewer(than other: ActiveWorkout?) -> Bool {
        guard let other else { return true }
        if other.clientId != clientId { return true }  // a different workout altogether
        return (updatedAt ?? startedAt) > (other.updatedAt ?? other.startedAt)
    }
}

enum WorkoutFormat {
    static func weight(_ kilos: Double) -> String {
        if kilos == 0 { return "Bodyweight" }
        return kilos.rounded() == kilos ? "\(Int(kilos)) kg" : "\(kilos.formatted(.number.precision(.fractionLength(0...2)))) kg"
    }

    /// "8 reps", or "30 s" for a timed move like the plank.
    static func reps(_ count: Int, exercise: String) -> String {
        exercise.localizedCaseInsensitiveContains("(seconds)") ? "\(count) s" : "\(count) reps"
    }

    static func clock(_ seconds: Int) -> String {
        let s = max(0, seconds)
        return String(format: "%d:%02d", s / 60, s % 60)
    }
}

/// What the phone and the Watch say to each other (WatchConnectivity dictionaries).
enum WorkoutWire {
    static let active = "active"  // the workout in progress (or none)
    static let ready = "ready"  // the phone's next workout, ready to start from the wrist
    static let finish = "finish"  // the Watch finished a workout: the phone logs it
    static let cancel = "cancel"  // the Watch stopped a workout without saving
    static let stamp = "stamp"

    static func encode(_ workout: ActiveWorkout?) -> Data {
        guard let workout, let data = try? JSONEncoder().encode(workout) else { return Data() }
        return data
    }

    static func decode(_ value: Any?) -> ActiveWorkout? {
        guard let data = value as? Data, !data.isEmpty else { return nil }
        return try? JSONDecoder().decode(ActiveWorkout.self, from: data)
    }
}
