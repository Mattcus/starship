import Foundation
import Testing
@testable import Starship

/// Phase 4 slice G: the build tracker on the phone.
struct BuildTests {
    // Made by the server's own rules (build.screen_json), so the field names are checked against it.
    static let buildJSON = #"""
    {"score": 63, "tier": "Athletic", "tiers": [{"floor": 0, "label": "Average"}, {"floor": 33, "label": "Athletic"}, {"floor": 66, "label": "Muscular"}], "direction": "up", "words": "Building over the last month.", "parts": [{"key": "lean", "label": "Lean mass", "value": "Index 20.7", "position": 69}, {"key": "strength", "label": "Strength", "value": "Bench press 1.17\u00d7", "position": 77}, {"key": "consistency", "label": "Consistency", "value": "1 of 12 workouts in 4 weeks", "position": 7}], "lifts": [{"key": "bench", "label": "Bench press", "max_kg": 93.5, "ratio": 1.17, "day": "2026-12-05", "position": 77}], "estimate": {"body_fat": 16.1, "lean_kg": 67.1, "ffmi": 20.7, "weight_kg": 80.0, "height_cm": 180.0, "body": "male"}, "trend": [{"day": "2026-11-01", "score": 43}, {"day": "2026-11-08", "score": 43}, {"day": "2026-11-15", "score": 43}, {"day": "2026-11-22", "score": 43}, {"day": "2026-11-29", "score": 43}, {"day": "2026-12-06", "score": 58}, {"day": "2026-12-07", "score": 63}], "measures": [{"kind": "weight", "label": "Weight", "unit": "kg", "value": 80.0, "day": "2026-12-07", "change": 0.0, "points": [{"day": "2026-10-26", "value": 80.0}, {"day": "2026-12-07", "value": 80.0}], "last_id": 6}, {"kind": "waist", "label": "Waist", "unit": "cm", "value": 85.0, "day": "2026-12-07", "change": -5.0, "points": [{"day": "2026-10-26", "value": 90.0}, {"day": "2026-12-07", "value": 85.0}], "last_id": 4}, {"kind": "neck", "label": "Neck", "unit": "cm", "value": 38.0, "day": "2026-12-07", "change": 0.0, "points": [{"day": "2026-10-26", "value": 38.0}, {"day": "2026-12-07", "value": 38.0}], "last_id": 5}], "kinds": [{"key": "weight", "label": "Weight", "unit": "kg"}, {"key": "waist", "label": "Waist", "unit": "cm"}, {"key": "neck", "label": "Neck", "unit": "cm"}, {"key": "hips", "label": "Hips", "unit": "cm"}, {"key": "chest", "label": "Chest", "unit": "cm"}, {"key": "arm", "label": "Arm", "unit": "cm"}, {"key": "thigh", "label": "Thigh", "unit": "cm"}], "needs": [], "goal_on_bridge": false}
    """#

    static func build() throws -> BuildTracker {
        try APIClient.decoder.decode(BuildTracker.self, from: Data(buildJSON.utf8))
    }

    @Test func buildDecodes() throws {
        let build = try Self.build()
        #expect(build.tier == "Athletic" && build.direction == "up")
        #expect(build.lifts.first?.maxKg == 93.5)
        #expect(build.estimate.bodyFat != nil)
        #expect(build.measures.contains { $0.kind == "waist" && $0.change == -5 })
        #expect(build.kinds.count == 7)
    }

    @Test func anOlderGymCacheStillOpens() throws {
        let screen = try APIClient.decoder.decode(GymScreen.self, from: Data(GymTests.screenJSON.utf8))
        #expect(screen.build == nil)
    }

    @Test func wordsForChangesAndNeeds() throws {
        let waist = try #require(try Self.build().measures.first { $0.kind == "waist" })
        #expect(Build.change(waist) == "−5 cm in 4 weeks")
        #expect(Build.needsLine([]) == nil)
        #expect(Build.needsLine(["height", "waist"]) == "For the body-fat guess, add your height and a waist measurement.")
    }

    @Test func aNewMeasurementShowsAtOnce() throws {
        var build = try Self.build()
        build.needs = ["hips"]
        let hips = try #require(build.kinds.first { $0.key == "hips" })
        Build.adding(kind: hips, value: 98, day: "2026-12-07", to: &build)
        #expect(build.measures.contains { $0.kind == "hips" && $0.value == 98 })
        #expect(build.needs.isEmpty)
        let waist = try #require(build.kinds.first { $0.key == "waist" })
        Build.adding(kind: waist, value: 84, day: "2026-12-08", to: &build)
        #expect(build.measures.first { $0.kind == "waist" }?.value == 84)
    }
}
