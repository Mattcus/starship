import Foundation
import Testing
@testable import Starship

/// Phase 4 slice F: the Gym screen and a workout run on the phone.
struct GymTests {
    // Made by the server's own rules (gym.screen), so the field names are checked against it.
    static let screenJSON = #"""
    {"date": "2026-12-07", "plan": {"id": 1, "name": "Starter: 3 days at the gym", "goal": "Build a steady habit and get a bit stronger each week.", "days_per_week": 3, "place": "gym", "place_label": "At a gym", "injuries": "", "written_by": "you", "days": [{"key": "A", "name": "Upper body", "kind": "strength", "minutes": 50, "outdoor": false, "distance_km": 0, "exercises": [{"name": "Bench press", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 120}, {"name": "Lat pulldown", "sets": 3, "reps": 10, "weight_kg": 35.0, "step_kg": 2.5, "rest_s": 90}, {"name": "Dumbbell shoulder press", "sets": 3, "reps": 10, "weight_kg": 10.0, "step_kg": 2.0, "rest_s": 90}, {"name": "Seated row", "sets": 3, "reps": 10, "weight_kg": 35.0, "step_kg": 2.5, "rest_s": 90}]}, {"key": "B", "name": "Lower body", "kind": "strength", "minutes": 50, "outdoor": false, "distance_km": 0, "exercises": [{"name": "Squat", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 150}, {"name": "Romanian deadlift", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 120}, {"name": "Leg press", "sets": 3, "reps": 10, "weight_kg": 60.0, "step_kg": 5.0, "rest_s": 90}, {"name": "Plank (seconds)", "sets": 3, "reps": 30, "weight_kg": 0.0, "step_kg": 0.0, "rest_s": 45}]}, {"key": "R", "name": "Easy run", "kind": "run", "minutes": 30, "outdoor": true, "distance_km": 4.0, "exercises": []}]}, "next": {"key": "B", "name": "Lower body", "kind": "strength", "minutes": 50, "outdoor": false, "distance_km": 0, "fit": {"status": "go", "words": "Good to go.", "minutes": 50, "slot": null, "weather": "", "done_this_week": 0, "target": 3}, "exercises": [{"name": "Squat", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 150, "change": "start", "why": "Starting weight from the plan.", "set_list": [{"set_no": 1, "reps": 8, "weight_kg": 40.0}, {"set_no": 2, "reps": 8, "weight_kg": 40.0}, {"set_no": 3, "reps": 8, "weight_kg": 40.0}]}, {"name": "Romanian deadlift", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 120, "change": "start", "why": "Starting weight from the plan.", "set_list": [{"set_no": 1, "reps": 8, "weight_kg": 40.0}, {"set_no": 2, "reps": 8, "weight_kg": 40.0}, {"set_no": 3, "reps": 8, "weight_kg": 40.0}]}, {"name": "Leg press", "sets": 3, "reps": 10, "weight_kg": 60.0, "step_kg": 5.0, "rest_s": 90, "change": "start", "why": "Starting weight from the plan.", "set_list": [{"set_no": 1, "reps": 10, "weight_kg": 60.0}, {"set_no": 2, "reps": 10, "weight_kg": 60.0}, {"set_no": 3, "reps": 10, "weight_kg": 60.0}]}, {"name": "Plank (seconds)", "sets": 3, "reps": 30, "weight_kg": 0.0, "step_kg": 0.0, "rest_s": 45, "change": "start", "why": "Starting weight from the plan.", "set_list": [{"set_no": 1, "reps": 30, "weight_kg": 0.0}, {"set_no": 2, "reps": 30, "weight_kg": 0.0}, {"set_no": 3, "reps": 30, "weight_kg": 0.0}]}]}, "week": {"done": 0, "target": 3, "days": [{"day": "2026-12-07", "label": "M", "done": false}, {"day": "2026-12-08", "label": "T", "done": false}, {"day": "2026-12-09", "label": "W", "done": false}, {"day": "2026-12-10", "label": "T", "done": false}, {"day": "2026-12-11", "label": "F", "done": false}, {"day": "2026-12-12", "label": "S", "done": false}, {"day": "2026-12-13", "label": "S", "done": false}]}, "recent": [{"id": 1, "day": "2026-12-05", "name": "Upper body", "kind": "strength", "status": "done", "shortened": false, "minutes": 50, "kj": 1395, "sets_done": 3, "exercises": ["Bench press"], "top": [{"exercise": "Bench press", "weight_kg": 40.0}]}], "places": [{"key": "gym", "label": "At a gym"}, {"key": "home", "label": "At home"}], "kj_today": 0, "weight_kg": 80, "generated_at": "2026-12-06T20:00:00+00:00"}
    """#

    static func screen() throws -> GymScreen {
        try APIClient.decoder.decode(GymScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func screenDecodes() throws {
        let screen = try Self.screen()
        #expect(screen.plan?.days.count == 3)
        #expect(screen.next?.key == "B")
        #expect(screen.next?.exercises.first?.setList.count == 3)
        #expect(screen.recent.first?.top.first?.exercise == "Bench press")
    }

    @Test func aWorkoutStartsFromTheNextDay() throws {
        let next = try #require(try Self.screen().next)
        let workout = ActiveWorkout(from: next)
        #expect(workout.setsTotal == next.exercises.reduce(0) { $0 + $1.setList.count })
        #expect(workout.setsDone == 0 && workout.restEnds == nil)
    }

    @Test func tickingASetStartsRestAndCarriesTheWeight() throws {
        var workout = ActiveWorkout(from: try #require(try Self.screen().next))
        let now = Date(timeIntervalSince1970: 1_000)
        workout.exercises[0].sets[0].weightKg = 45
        workout.toggle(exercise: 0, set: 0, now: now)
        #expect(workout.setsDone == 1)
        #expect(workout.restEnds == now.addingTimeInterval(TimeInterval(workout.exercises[0].restS)))
        #expect(workout.exercises[0].sets.dropFirst().allSatisfy { $0.weightKg == 45 })
        workout.toggle(exercise: 0, set: 0, now: now)  // untick
        #expect(workout.setsDone == 0 && workout.restEnds == nil)
    }

    @Test func aWorkoutSurvivesAnEncodeRoundTrip() throws {
        let workout = ActiveWorkout(from: try #require(try Self.screen().next))
        let back = try JSONDecoder().decode(ActiveWorkout.self, from: JSONEncoder().encode(workout))
        #expect(back == workout)
    }

    @Test func loggingMarksTodayInTheWeek() throws {
        var screen = try Self.screen()
        let before = screen.week.done
        let workout = ActiveWorkout(from: try #require(screen.next))
        Gym.logged(workout, today: screen.date, in: &screen)
        Gym.logged(workout, today: screen.date, in: &screen)  // twice counts once
        #expect(screen.week.done == before + 1)
        #expect(screen.week.days.first { $0.day == screen.date }?.done == true)
    }

    @Test func wordsForWeightsAndTime() {
        #expect(Gym.weight(0) == "Bodyweight")
        #expect(Gym.weight(42.5) == "42.5 kg")
        #expect(Gym.weight(40) == "40 kg")
        #expect(Gym.clock(125) == "2:05")
        #expect(Gym.changeSymbol("up") != nil && Gym.changeSymbol("same") == nil)
    }
}
