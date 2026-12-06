import Foundation
import Testing
@testable import Starship

struct HealthTests {
    let calendar = Calendar.melbourne

    func at(_ day: Int, _ hour: Int, _ minute: Int = 0) -> Date {
        calendar.date(from: DateComponents(year: 2026, month: 12, day: day, hour: hour, minute: minute))!
    }

    @Test func overlappingSleepCountsOnceTowardTheMorningItEnds() {
        // Watch: 10:30pm to 6:30am. Phone: 11pm to 6am (inside the Watch stretch). A nap the next afternoon.
        let totals = HealthBridge.mergedMinutesByDay([
            (at(6, 22, 30), at(7, 6, 30)),
            (at(6, 23), at(7, 6)),
            (at(7, 14), at(7, 14, 30)),
        ], calendar: calendar)
        #expect(totals == ["2026-12-07": 8 * 60 + 30])  // 8 hours overnight, counted once, plus the 30-minute nap  // 8h 30m overnight, counted once, plus the 30-minute nap
        #expect(totals["2026-12-06"] == nil)
    }

    @Test func emptyOrBackwardsStretchesAreIgnored() {
        let totals = HealthBridge.mergedMinutesByDay([(at(7, 6), at(7, 6)), (at(7, 7), at(7, 6))], calendar: calendar)
        #expect(totals.isEmpty)
    }

    @Test func sampleDaysAreBelievable() {
        let rows = HealthSample.days(14, calendar: calendar, now: at(7, 9))
        #expect(Set(rows.map(\.day)).count == 14)
        #expect(rows.contains { $0.day == "2026-12-07" && $0.kind == "sleep_minutes" })
        for row in rows where row.kind == "sleep_minutes" { #expect(row.value >= 330 && row.value <= 490) }
        for row in rows where row.kind == "resting_hr" { #expect(row.value >= 54 && row.value <= 63) }
        #expect(rows.filter { $0.kind == "workouts" }.count >= 4)
    }

    @Test func observatoryHealthDecodes() throws {
        let json = #"{"sleep_minutes": 342, "sleep": "5h 42m", "resting_hr": 58, "poor_sleep": true}"#
        let health = try APIClient.decoder.decode(ObservatoryHealth.self, from: Data(json.utf8))
        #expect(health.sleep == "5h 42m")
        #expect(health.restingHr == 58)
        #expect(health.poorSleep)
    }
}
