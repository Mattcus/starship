import Foundation
import Testing
@testable import Starship

/// Phase 4 slice H: the workout model the phone and the Watch share, and how the two catch up.
struct WatchSyncTests {
    static func workout() throws -> ActiveWorkout {
        let screen = try APIClient.decoder.decode(GymScreen.self, from: Data(GymTests.screenJSON.utf8))
        return ActiveWorkout(from: try #require(screen.next), now: Date(timeIntervalSince1970: 1_000))
    }

    @Test func theCurrentSetMovesOnInOrder() throws {
        var workout = try Self.workout()
        #expect(workout.current?.exercise == 0 && workout.current?.set == 0)
        workout.toggle(exercise: 0, set: 0, now: Date(timeIntervalSince1970: 1_010))
        #expect(workout.current?.exercise == 0 && workout.current?.set == 1)
        for (e, item) in workout.exercises.enumerated() {
            for s in item.sets.indices where !workout.exercises[e].sets[s].done { workout.toggle(exercise: e, set: s) }
        }
        #expect(workout.current == nil && workout.allDone)
    }

    @Test func nudgesStepAndStopAtZero() throws {
        var workout = try Self.workout()
        let before = workout.exercises[0].sets[0].weightKg
        workout.nudgeWeight(exercise: 0, set: 0, up: true)
        #expect(workout.exercises[0].sets[0].weightKg == before + workout.exercises[0].stepKg)
        for _ in 0..<100 { workout.nudgeWeight(exercise: 0, set: 0, up: false) }
        #expect(workout.exercises[0].sets[0].weightKg == 0)
        workout.nudgeReps(exercise: 0, set: 0, up: false)
        #expect(workout.exercises[0].sets[0].reps == workout.exercises[0].sets[0].targetReps - 1)
        #expect(workout.updatedAt != nil)
    }

    @Test func theNewerCopyWins() throws {
        let start = try Self.workout()
        var onWatch = start
        onWatch.toggle(exercise: 0, set: 0, now: Date(timeIntervalSince1970: 2_000))
        var onPhone = start
        onPhone.toggle(exercise: 1, set: 0, now: Date(timeIntervalSince1970: 1_500))
        #expect(onWatch.isNewer(than: onPhone) && !onPhone.isNewer(than: onWatch))
        #expect(start.isNewer(than: nil))
        var other = start
        other.clientId = "another"
        #expect(other.isNewer(than: onWatch))  // a different workout always replaces
    }

    @Test func theWireCarriesAWorkoutAndNothing() throws {
        let workout = try Self.workout()
        #expect(WorkoutWire.decode(WorkoutWire.encode(workout)) == workout)
        #expect(WorkoutWire.decode(WorkoutWire.encode(nil)) == nil)
        #expect(WorkoutWire.decode("junk") == nil)
    }

    @Test func formatsForBothScreens() {
        #expect(WorkoutFormat.reps(30, exercise: "Plank (seconds)") == "30 s")
        #expect(WorkoutFormat.reps(8, exercise: "Squat") == "8 reps")
        #expect(WorkoutFormat.weight(2.5) == "2.5 kg")
    }
}
