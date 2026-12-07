import Foundation
import Testing
@testable import Starship

/// Catch-up slice B: the evening wrap and Sunday planning decode from the server's shapes.
struct WeekPlanTests {
    @Test func eveningWrapDecodes() throws {
        let json = #"""
        {"date": "2026-12-13", "done": [{"title": "Finished Cue sheet", "detail": "Bravado Score", "symbol": "checkmark.seal.fill", "kind": "mission"}],
         "done_count": 3,
         "tomorrow": {"date": "2026-12-14", "day_type": {"key": "office", "label": "Office day"},
                      "first_event": {"title": "Dentist", "start_at": "2026-12-13T23:00:00+00:00"},
                      "top": {"title": "Score V1", "quest": "Bravado Score", "mission_id": 3}},
         "wind_down": "Wind-down from 9:30 pm. Lights out around 10:30 pm."}
        """#
        let wrap = try APIClient.decoder.decode(EveningWrap.self, from: Data(json.utf8))
        #expect(wrap.doneCount == 3 && wrap.done.first?.title == "Finished Cue sheet")
        #expect(wrap.tomorrow.dayType.label == "Office day" && wrap.tomorrow.top?.quest == "Bravado Score")
        #expect(NavCalendar.time(try #require(wrap.tomorrow.firstEvent).startAt) == "10:00 am")
    }

    @Test func aBridgeCachedBeforeThisStillOpens() throws {
        let line = #"{"week_start": "2026-12-14", "offer": true, "locked": false, "focus": [], "navigator": "Nova"}"#
        let decoded = try APIClient.decoder.decode(WeekPlanLine.self, from: Data(line.utf8))
        #expect(decoded.offer && decoded.navigator == "Nova")
    }

    @Test func weekPlanScreenDecodes() throws {
        let json = #"""
        {"week_start": "2026-12-14", "label": "Week of 14 December", "navigator": {"id": 2, "name": "Nova"},
         "look_back": {"wins": [{"title": "Trained: Push", "detail": "45 min", "symbol": "figure.strengthtraining.traditional"}],
                       "win_count": 1, "slipped": [{"title": "Send stems", "detail": "Bravado Score", "due": "2026-12-11"}],
                       "slipped_count": 1, "energy": null},
         "goals": [{"id": 1, "title": "Release the album", "area": "creative", "why": ""}],
         "blocks": [],
         "coming_up": [{"kind": "date", "title": "Tom's birthday", "detail": "Turning 40", "date": "2026-12-17", "at": null, "symbol": "gift.fill"},
                       {"kind": "event", "title": "Gig", "detail": "", "date": "2026-12-16", "at": "2026-12-16T08:00:00+00:00", "symbol": "calendar"}],
         "scout": [{"id": 9, "title": "Composer, short film", "detail": "Strong fit", "closes_this_week": true}],
         "plan": {"week_start": "2026-12-14", "focus_goal_ids": [1], "energy": 4, "locked_at": null}}
        """#
        let screen = try APIClient.decoder.decode(WeekPlanScreen.self, from: Data(json.utf8))
        #expect(screen.navigator?.name == "Nova" && screen.lookBack.slipped.first?.due == "2026-12-11")
        #expect(screen.plan.focusGoalIds == [1] && screen.plan.energy == 4 && screen.plan.lockedAt == nil)
        #expect(screen.comingUp.count == 2 && screen.scout.first?.closesThisWeek == true)
        #expect(WeekPlanView.dayLabel("2026-12-17", long: true) == "Thursday 17 December")
    }

    @Test func aChangeOnlySendsWhatChanged() throws {
        let data = try #require(AppModel.encode(WeekPlanChange(weekStart: "2026-12-14", focusGoalIds: [1, 2])))
        let sent = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(sent["focus_goal_ids"] as? [Int] == [1, 2] && sent["energy"] == nil && sent["week_start"] as? String == "2026-12-14")
    }

    @Test func energyWords() {
        #expect(WeekPlanView.energyWord(1) == "Drained" && WeekPlanView.energyWord(5) == "Great" && WeekPlanView.energyWord(9) == "Great")
    }
}
