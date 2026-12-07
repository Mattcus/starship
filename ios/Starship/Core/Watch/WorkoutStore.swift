import Foundation
import Observation

/// The workout in progress on the phone (Phase 4, slices F and H): kept across launches, and kept in step with the
/// Watch. Whichever device changed it last wins.
@Observable
final class WorkoutStore {
    static let shared = WorkoutStore()
    private static let key = "gym.activeWorkout"

    /// The workout running now, on the phone or the wrist.
    private(set) var active: ActiveWorkout?
    /// The next workout from the plan, so it can be started from the Watch.
    private(set) var ready: ActiveWorkout?
    /// Workouts already finished or stopped, so a late message from the Watch can't bring one back.
    private var closed: Set<String> = []

    private init() {
        if let data = UserDefaults.standard.data(forKey: Self.key) {
            active = try? JSONDecoder().decode(ActiveWorkout.self, from: data)
        }
    }

    /// A change made on the phone: keep it and tell the Watch.
    func set(_ workout: ActiveWorkout?) {
        var workout = workout
        if workout != nil, workout?.updatedAt == nil { workout?.updatedAt = .now }
        if workout == nil, let old = active { closed.insert(old.clientId) }
        store(workout)
        WatchLink.shared.send(active: active, ready: ready)
    }

    /// A change from the Watch: keep it if it's newer. Nothing is sent back.
    func received(_ workout: ActiveWorkout?, clearing clientId: String? = nil) {
        if let clientId {
            closed.insert(clientId)
            if active?.clientId == clientId { store(nil) }
            return
        }
        if let workout, !closed.contains(workout.clientId), workout.isNewer(than: active) { store(workout) }
    }

    /// The plan's next workout, offered to the Watch.
    func offer(_ workout: ActiveWorkout?) {
        guard workout?.dayKey != ready?.dayKey || workout?.name != ready?.name || (workout == nil) != (ready == nil) else { return }
        ready = workout
        WatchLink.shared.send(active: active, ready: ready)
    }

    private func store(_ workout: ActiveWorkout?) {
        active = workout
        if let workout, let data = try? JSONEncoder().encode(workout) {
            UserDefaults.standard.set(data, forKey: Self.key)
        } else {
            UserDefaults.standard.removeObject(forKey: Self.key)
        }
    }
}
