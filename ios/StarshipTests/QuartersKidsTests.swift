import Foundation
import Testing
@testable import Starship

/// The kids in the Quarters (Phase 5, slice E).
struct QuartersKidsTests {
    // Made by the server's own rules (quarters.kids_json) on 7 Dec 2026, with a wet Saturday ahead.
    static let screenJSON = #"""
    {"date": "2026-12-07", "pressing": [], "admin": [{"id": 1, "client_id": "a1", "kind": "appointment", "title": "Dentist", "person": "Flynn", "due": "2026-12-10", "due_time": "10:00", "warn_days": 2, "repeat_months": 0, "place": "", "kept_at": "", "cost_cents": null, "notes": "", "status": "open", "done_on": null, "when": "Thursday at 10:00 am", "pressing": false}], "kinds": [{"key": "renewal", "label": "Renewals", "warn_days": 30}, {"key": "appointment", "label": "Appointments", "warn_days": 2}, {"key": "enrolment", "label": "Enrolments", "warn_days": 21}, {"key": "document", "label": "Documents", "warn_days": 0}], "kids": {"children": [{"id": 1, "client_id": "kid-1", "name": "Flynn", "circle": "child", "relationship": "", "catchup_days": 0, "catchup": "No rhythm", "last_in_touch": null, "in_touch": "Not logged yet", "catchup_due": false, "birthday": {"month": 3, "day": 2, "year": 2023}, "next_birthday": "In 85 days (2 Mar) · turning 4", "gifts": [], "notes": "", "datenight_days": 0, "break_days": 0, "school": "Little Gum Kinder", "school_info": "Drop-off 8:30", "age": "3 years old", "routines": [{"id": 1, "title": "Flynn's bedtime", "cadence": "daily", "time_segment": "evening", "room": "quarters", "active": true, "steps": [{"title": "Bath", "minutes": 10}], "minutes": 10, "streak": 0, "best_streak": 0, "done_today": false, "due_today": true, "scheduled_today": true, "fits_now": false}], "milestones": [{"id": 1, "client_id": "m1", "person": "1", "title": "First steps", "on": "2024-03-20", "when": "20 Mar 2024 · 2 years ago", "notes": ""}], "admin": [{"id": 1, "client_id": "a1", "kind": "appointment", "title": "Dentist", "person": "Flynn", "due": "2026-12-10", "due_time": "10:00", "warn_days": 2, "repeat_months": 0, "place": "", "kept_at": "", "cost_cents": null, "notes": "", "status": "open", "done_on": null, "when": "Thursday at 10:00 am", "pressing": false}]}], "ideas": [{"id": 2, "client_id": "k2", "for_whom": "kids", "text": "Library story time", "setting": "indoor", "cost": 0, "notes": "", "last_used": null}, {"id": 1, "client_id": "k1", "for_whom": "kids", "text": "Playground", "setting": "outdoor", "cost": 0, "notes": "", "last_used": null}], "day": {"date": "2026-12-12", "words": "Saturday", "weather": "Rain, 12°, 80% rain", "outdoor": false}, "picks": [{"id": 2, "client_id": "k2", "for_whom": "kids", "text": "Library story time", "setting": "indoor", "cost": 0, "notes": "", "last_used": null}]}, "generated_at": "2026-12-06T22:00:00+00:00"}
    """#

    static func screen() throws -> QuartersScreen {
        try APIClient.decoder.decode(QuartersScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func kidsDecode() throws {
        let kids = try #require(try Self.screen().kids)
        let flynn = try #require(kids.children.first)
        #expect(flynn.person.name == "Flynn" && flynn.person.circle == "child" && flynn.age == "3 years old")
        #expect(flynn.person.school == "Little Gum Kinder" && flynn.person.schoolInfo == "Drop-off 8:30")
        #expect(flynn.routines.first?.title == "Flynn's bedtime" && flynn.routines.first?.steps.first?.title == "Bath")
        #expect(flynn.milestones.first?.when == "20 Mar 2024 · 2 years ago" && flynn.milestones.first?.person == "1")
        #expect(flynn.admin.first?.title == "Dentist")
        #expect(kids.day?.words == "Saturday" && kids.day?.outdoor == false)
        #expect(kids.picks.map(\.text) == ["Library story time"] && kids.ideas.count == 2)
    }

    @Test func aKidSurvivesTheCache() throws {
        let kids = try #require(try Self.screen().kids)
        let again = try APIClient.decoder.decode(QuartersKids.self, from: AppModel.encode(kids) ?? Data())
        #expect(again.children == kids.children)
    }

    @Test func anOlderCacheStillDecodes() throws {
        let screen = try APIClient.decoder.decode(QuartersScreen.self, from: Data(QuartersPartnerTests.screenJSON.utf8))
        #expect(screen.kids == nil)
        #expect(screen.partner?.person?.school == nil)  // people from before slice E have no school
    }

    @Test func aChildAndAMilestoneEncodeTheWayTheShipReadsThem() throws {
        var kid = PersonRecord.blank(circle: "child")
        kid.name = "Flynn"
        kid.school = "Little Gum Kinder"
        let json = try #require(try JSONSerialization.jsonObject(with: AppModel.encode(kid) ?? Data()) as? [String: Any])
        #expect(json["circle"] as? String == "child" && json["school"] as? String == "Little Gum Kinder" && json["school_info"] as? String == "")
        #expect(json["datenight_days"] == nil)
        let milestone = MilestoneRecord.blank(for: kid.clientId)
        let encoded = try #require(try JSONSerialization.jsonObject(with: AppModel.encode(milestone) ?? Data()) as? [String: Any])
        #expect(encoded["person"] as? String == kid.clientId && encoded["on"] is String)
    }
}
