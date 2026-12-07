import Foundation
import Testing
@testable import Starship

/// The Gym's plan editor: places, the exercise library, and a draft plan sent whole.
struct GymEditorTests {
    // Made by the server's own rules (gym.screen) with today switched to Home; the library is trimmed to keep it short.
    static let screenJSON = #"""
    {"date": "2026-12-07", "plan": {"id": 1, "name": "Starter: 2 days at the gym", "goal": "Build a steady habit and get a bit stronger each week.", "days_per_week": 2, "place": "gym", "place_label": "Gym", "injuries": "", "written_by": "you", "days": [{"key": "A", "name": "Upper body", "kind": "strength", "minutes": 50, "outdoor": false, "distance_km": 0, "place": "", "exercises": [{"name": "Bench press", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 120}, {"name": "Lat pulldown", "sets": 3, "reps": 10, "weight_kg": 35.0, "step_kg": 2.5, "rest_s": 90}, {"name": "Dumbbell shoulder press", "sets": 3, "reps": 10, "weight_kg": 10.0, "step_kg": 2.0, "rest_s": 90}, {"name": "Seated row", "sets": 3, "reps": 10, "weight_kg": 35.0, "step_kg": 2.5, "rest_s": 90}]}, {"key": "B", "name": "Lower body", "kind": "strength", "minutes": 50, "outdoor": false, "distance_km": 0, "place": "", "exercises": [{"name": "Squat", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 150}, {"name": "Romanian deadlift", "sets": 3, "reps": 8, "weight_kg": 40.0, "step_kg": 2.5, "rest_s": 120}, {"name": "Leg press", "sets": 3, "reps": 10, "weight_kg": 60.0, "step_kg": 5.0, "rest_s": 90}, {"name": "Plank (seconds)", "sets": 3, "reps": 30, "weight_kg": 0.0, "step_kg": 0.0, "rest_s": 45}]}]}, "next": {"key": "A", "name": "Upper body", "kind": "strength", "minutes": 50, "outdoor": false, "distance_km": 0, "place": {"key": "home", "name": "Home", "picked": true}, "fit": {"status": "go", "words": "Good to go.", "minutes": 50, "slot": null, "weather": "", "done_this_week": 0, "target": 2}, "swaps": ["Bench press \u2192 Push-ups", "Lat pulldown \u2192 Table row", "Seated row \u2192 Dumbbell row"], "exercises": [{"name": "Push-ups", "sets": 3, "reps": 8, "weight_kg": 0, "step_kg": 0, "rest_s": 120, "change": "start", "why": "", "set_list": [{"set_no": 1, "reps": 8, "weight_kg": 0}, {"set_no": 2, "reps": 8, "weight_kg": 0}, {"set_no": 3, "reps": 8, "weight_kg": 0}]}, {"name": "Table row", "sets": 3, "reps": 10, "weight_kg": 0, "step_kg": 0, "rest_s": 90, "change": "start", "why": "", "set_list": [{"set_no": 1, "reps": 10, "weight_kg": 0}, {"set_no": 2, "reps": 10, "weight_kg": 0}, {"set_no": 3, "reps": 10, "weight_kg": 0}]}, {"name": "Dumbbell shoulder press", "sets": 3, "reps": 10, "weight_kg": 10.0, "step_kg": 2.0, "rest_s": 90, "change": "start", "why": "Starting weight from the plan.", "set_list": [{"set_no": 1, "reps": 10, "weight_kg": 10.0}, {"set_no": 2, "reps": 10, "weight_kg": 10.0}, {"set_no": 3, "reps": 10, "weight_kg": 10.0}]}, {"name": "Dumbbell row", "sets": 3, "reps": 10, "weight_kg": 12, "step_kg": 2, "rest_s": 90, "change": "start", "why": "Starting weight from the plan.", "set_list": [{"set_no": 1, "reps": 10, "weight_kg": 12}, {"set_no": 2, "reps": 10, "weight_kg": 12}, {"set_no": 3, "reps": 10, "weight_kg": 12}]}]}, "week": {"done": 0, "target": 2, "days": [{"day": "2026-12-07", "label": "M", "done": false}, {"day": "2026-12-08", "label": "T", "done": false}, {"day": "2026-12-09", "label": "W", "done": false}, {"day": "2026-12-10", "label": "T", "done": false}, {"day": "2026-12-11", "label": "F", "done": false}, {"day": "2026-12-12", "label": "S", "done": false}, {"day": "2026-12-13", "label": "S", "done": false}]}, "recent": [], "places": [{"key": "gym", "label": "At a gym"}, {"key": "home", "label": "At home"}], "locations": [{"key": "gym", "name": "Gym", "kind": "gym", "equipment": ["barbell", "rack", "bench", "dumbbells", "kettlebell", "cable", "machines", "pullup", "bands"], "equipment_labels": ["Barbell and plates", "Squat rack", "Bench", "Dumbbells", "Kettlebell", "Cable machine", "Leg press and other machines", "Pull-up bar", "Resistance bands"], "today": false, "in_plan": true}, {"key": "home", "name": "Home", "kind": "home", "equipment": ["dumbbells"], "equipment_labels": ["Dumbbells"], "today": true, "in_plan": false}], "equipment": [{"key": "barbell", "label": "Barbell and plates"}, {"key": "rack", "label": "Squat rack"}, {"key": "bench", "label": "Bench"}, {"key": "dumbbells", "label": "Dumbbells"}, {"key": "kettlebell", "label": "Kettlebell"}, {"key": "cable", "label": "Cable machine"}, {"key": "machines", "label": "Leg press and other machines"}, {"key": "pullup", "label": "Pull-up bar"}, {"key": "bands", "label": "Resistance bands"}], "patterns": [{"key": "push_h", "label": "Chest push"}, {"key": "push_v", "label": "Shoulder push"}, {"key": "pull_v", "label": "Pull down"}, {"key": "pull_h", "label": "Row"}, {"key": "squat", "label": "Squat"}, {"key": "hinge", "label": "Hinge"}, {"key": "glute", "label": "Glutes"}, {"key": "lunge", "label": "Single leg"}, {"key": "core", "label": "Core"}, {"key": "triceps", "label": "Arms (push)"}, {"key": "biceps", "label": "Arms (pull)"}], "library": [{"name": "Bench press", "pattern": "push_h", "needs": ["barbell", "bench"], "weight_kg": 40, "step_kg": 2.5, "sets": 3, "reps": 8, "rest_s": 120, "pattern_label": "Chest push"}, {"name": "Dumbbell bench press", "pattern": "push_h", "needs": ["dumbbells", "bench"], "weight_kg": 14, "step_kg": 2, "sets": 3, "reps": 10, "rest_s": 90, "pattern_label": "Chest push"}, {"name": "Push-ups", "pattern": "push_h", "needs": [], "weight_kg": 0, "step_kg": 0, "sets": 3, "reps": 10, "rest_s": 60, "pattern_label": "Chest push"}, {"name": "Lat pulldown", "pattern": "pull_v", "needs": ["cable"], "weight_kg": 35, "step_kg": 2.5, "sets": 3, "reps": 10, "rest_s": 90, "pattern_label": "Pull down"}, {"name": "Pull-ups", "pattern": "pull_v", "needs": ["pullup"], "weight_kg": 0, "step_kg": 0, "sets": 3, "reps": 5, "rest_s": 120, "pattern_label": "Pull down"}, {"name": "Seated row", "pattern": "pull_h", "needs": ["cable"], "weight_kg": 35, "step_kg": 2.5, "sets": 3, "reps": 10, "rest_s": 90, "pattern_label": "Row"}, {"name": "Barbell row", "pattern": "pull_h", "needs": ["barbell"], "weight_kg": 40, "step_kg": 2.5, "sets": 3, "reps": 8, "rest_s": 90, "pattern_label": "Row"}, {"name": "Dumbbell row", "pattern": "pull_h", "needs": ["dumbbells"], "weight_kg": 12, "step_kg": 2, "sets": 3, "reps": 10, "rest_s": 75, "pattern_label": "Row"}, {"name": "Table row", "pattern": "pull_h", "needs": [], "weight_kg": 0, "step_kg": 0, "sets": 3, "reps": 8, "rest_s": 60, "pattern_label": "Row"}], "kj_today": 0, "weight_kg": 80, "generated_at": "2026-12-06T21:00:00+00:00"}
    """#

    static func screen() throws -> GymScreen {
        try APIClient.decoder.decode(GymScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func screenDecodesPlacesAndTodaysSwaps() throws {
        let screen = try Self.screen()
        #expect(screen.locations?.map(\.key) == ["gym", "home"])
        #expect(screen.locations?.first { $0.key == "home" }?.today == true)
        #expect(screen.next?.place?.picked == true && screen.next?.place?.name == "Home")
        #expect(screen.next?.swaps?.contains("Bench press → Push-ups") == true)
        #expect(screen.equipment?.count == 9)
    }

    @Test func anOlderCacheStillDecodes() throws {
        let screen = try GymTests.screen()
        #expect(screen.locations == nil && screen.library == nil && screen.next?.place == nil)
    }

    @Test func aDraftEncodesTheWayTheShipReadsIt() throws {
        let plan = try #require(try Self.screen().plan)
        var draft = PlanDraft(plan)
        draft.addDay(run: false)
        #expect(draft.days.last?.key == "C" && draft.problem == "Day C needs an exercise.")
        draft.days[2].exercises.append(ExerciseDraft(name: "Dumbbell curl", sets: 2, reps: 12, weightKg: 8, stepKg: 2, restS: 60))
        #expect(draft.problem == nil)
        let data = try #require(AppModel.encode(draft))
        let json = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(json["days_per_week"] as? Int == 2)
        let days = try #require(json["days"] as? [[String: Any]])
        let curl = try #require((days[2]["exercises"] as? [[String: Any]])?.first)
        #expect(curl["weight_kg"] as? Double == 8 && curl["rest_s"] as? Int == 60 && curl["id"] == nil)
        #expect(draft.record(id: 1, placeLabel: "Gym", writtenBy: "you").days.count == 3)
    }

    @Test func swapsKeepSetsAndFollowTheKit() throws {
        let screen = try Self.screen()
        let library = try #require(screen.library)
        let home = GymKit.equipment(for: "home", in: try #require(screen.locations))
        let options = GymKit.alternatives(to: "Bench press", in: library, equipment: home)
        #expect(options.map(\.name) == ["Push-ups"])
        #expect(GymKit.alternatives(to: "Bench press", in: library, equipment: nil).count == 2)
        var bench = ExerciseDraft(name: "Bench press", sets: 4, reps: 6, weightKg: 60, stepKg: 2.5, restS: 120)
        bench.swap(to: options[0])
        #expect(bench.name == "Push-ups" && bench.sets == 4 && bench.reps == 10 && bench.weightKg == 0)  // bodyweight reps
        let missing = GymKit.missing("Bench press", in: library, equipment: home, labels: screen.equipment ?? [])
        #expect(missing == "Needs barbell and plates and bench")
        #expect(GymKit.missing("Sled push", in: library, equipment: home, labels: []) == nil)
    }
}
