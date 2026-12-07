import Foundation
import Testing
@testable import Starship

struct SettingsTests {
    @Test func decodesTheSettingsScreen() throws {
        let json = """
        {"ship": {"answered_at": "2026-12-08T09:00:00+00:00"},
         "ai": {"configured": true, "today_calls": 3, "today_limit": 60, "month_calls": 40, "month_call_limit": 900,
                "month_spend_cents": 1275, "month_spend_limit_cents": 1500, "share": 0.85,
                "warning": "85% of a cap used.", "resets_at": "2027-01-01T00:00:00+11:00"},
         "notifications": {"enabled": true, "max_per_day": 8, "quiet_hours": "22:00-08:00"}}
        """
        let screen = try APIClient.decoder.decode(SettingsScreen.self, from: Data(json.utf8))
        #expect(screen.ai.monthSpendCents == 1275 && screen.ai.warning != nil)
        #expect(AISpending.dollars(screen.ai.monthSpendCents) == "US$12.75")
        #expect(screen.notifications.maxPerDay == 8)
    }

    @Test func quietHoursRoundTrip() {
        let budget = NotificationBudget(enabled: true, maxPerDay: 8, quietHours: "21:30-07:05")
        let range = try! #require(budget.quietRange)
        #expect(range.start == 21 * 60 + 30 && range.end == 7 * 60 + 5)
        #expect(NotificationBudget.hours(start: range.start, end: 6 * 60) == "21:30-06:00")
        #expect(NotificationBudget(enabled: true, maxPerDay: 1, quietHours: "late").quietRange == nil)
    }

    @Test func lastAnsweredLine() {
        let now = Date(timeIntervalSince1970: 1_000_000)
        #expect(ShipStatusRow.lastAnswered(nil, now: now) == "Hasn't answered yet")
        #expect(ShipStatusRow.lastAnswered(now.addingTimeInterval(-20), now: now) == "Last answered just now")
    }

    @Test func notificationChangeOnlySendsWhatChanged() throws {
        let data = try #require(AppModel.encode(NotificationChange(maxPerDay: 3)))
        let object = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        #expect(object?["max_per_day"] as? Int == 3)
        #expect(object?["quiet_hours"] == nil)
    }
}
