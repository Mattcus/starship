import Foundation
import Testing
@testable import Starship

/// The Quarters' home section (Phase 5, slice B).
struct QuartersHomeTests {
    // Made by the server's own rules (quarters.screen) on 7 Dec 2026; life admin left out.
    static let screenJSON = #"""
    {"date": "2026-12-07", "pressing": [{"key": "homejob-2", "section": "home", "kind": "job", "id": 2, "title": "Smoke alarms", "person": "", "due": "2026-12-05", "when": "2 days overdue", "overdue": true, "starts": "2026-12-05"}, {"key": "warranty-1", "section": "home", "kind": "warranty", "id": 1, "title": "Warranty: Fridge", "person": "", "due": "2026-12-20", "when": "Ends in 13 days (20 Dec)", "overdue": false, "starts": "2026-11-20"}], "admin": [], "kinds": [{"key": "renewal", "label": "Renewals", "warn_days": 30}, {"key": "appointment", "label": "Appointments", "warn_days": 2}, {"key": "enrolment", "label": "Enrolments", "warn_days": 21}, {"key": "document", "label": "Documents", "warn_days": 0}], "home": {"jobs": [{"id": 2, "client_id": "j2", "title": "Smoke alarms", "every_days": 365, "every": "Every year", "next_due": "2026-12-05", "last_done": null, "warn_days": 0, "evening_before": false, "notes": "", "when": "2 days overdue", "pressing": true}, {"id": 1, "client_id": "j1", "title": "Bins out", "every_days": 7, "every": "Every week", "next_due": "2026-12-08", "last_done": null, "warn_days": 0, "evening_before": true, "notes": "", "when": "Tomorrow", "pressing": false}], "projects": [{"id": 1, "client_id": "p1", "title": "Paint the study", "steps": [{"text": "Pick a colour", "done": true}, {"text": "Buy paint", "done": false}], "budget_cents": 25000, "notes": "", "status": "open", "done_steps": 1, "next_step": "Buy paint"}], "wishes": [{"id": 1, "client_id": "w1", "title": "Outdoor setting", "for_person": "home", "price_cents": 89900, "link": "", "notes": "", "status": "wanted", "goal_id": null, "saved_cents": null}], "warranties": [{"id": 1, "client_id": "r1", "item": "Fridge", "bought_at": "The Good Guys", "bought_on": "2025-12-20", "ends_on": "2026-12-20", "link": "", "notes": "", "expired": false, "when": "Cover ends in 13 days (20 Dec)"}], "shopping": [{"id": 1, "client_id": "s1", "name": "Light globes", "amount": "4", "ticked": false}], "groceries": [{"id": 1, "name": "Milk", "amount": "2 L", "ticked": false, "from_plan": false}], "every": [{"days": 7, "label": "Every week"}, {"days": 14, "label": "Every fortnight"}, {"days": 30, "label": "Every month"}, {"days": 91, "label": "Every 3 months"}, {"days": 182, "label": "Every 6 months"}, {"days": 365, "label": "Every year"}]}, "generated_at": "2026-12-06T22:00:00+00:00"}
    """#

    static func screen() throws -> QuartersScreen {
        try APIClient.decoder.decode(QuartersScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func homeDecodes() throws {
        let home = try #require(try Self.screen().home)
        #expect(home.jobs.map(\.title) == ["Smoke alarms", "Bins out"] && home.jobs[1].eveningBefore)
        #expect(home.projects.first?.nextStep == "Buy paint" && home.projects.first?.steps.count == 2)
        #expect(home.wishes.first?.priceCents == 89900 && home.wishes.first?.goalId == nil)
        #expect(home.warranties.first?.when == "Cover ends in 13 days (20 Dec)")
        #expect(home.shopping.first?.key == "1" && home.groceries.first?.name == "Milk")
        #expect(home.every.count == 6)
    }

    @Test func pressingCarriesHomeItems() throws {
        let screen = try Self.screen()
        #expect(screen.pressing.map(\.section) == ["home", "home"])
        #expect(screen.pressing.map(\.kind) == ["job", "warranty"])
    }

    @Test func anOlderCacheStillDecodes() throws {
        let screen = try APIClient.decoder.decode(QuartersScreen.self, from: Data(QuartersTests.screenJSON.utf8))
        #expect(screen.home == nil)
    }

    @Test func dollarsRoundTrip() {
        #expect(Dollars.cents("$899") == 89900 && Dollars.cents("1,250.50") == 125050 && Dollars.cents("") == nil)
        #expect(Dollars.text(89900) == "899" && Dollars.text(125050) == "1250.50" && Dollars.text(nil) == "")
    }

    @Test func aJobEncodesTheWayTheShipReadsIt() throws {
        var job = HomeJobRecord.blank()
        job.title = "Bins out"
        job.eveningBefore = true
        let data = try #require(AppModel.encode(job))
        let json = try #require(JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(json["every_days"] as? Int == 7 && json["evening_before"] as? Bool == true)
        #expect(json["client_id"] as? String == job.clientId && json["next_due"] as? String != nil)
        var rows = [job]
        job.title = "Bins and recycling"
        QuartersHomeView.upsert(&rows, job)
        #expect(rows.count == 1 && rows[0].title == "Bins and recycling")
    }
}
