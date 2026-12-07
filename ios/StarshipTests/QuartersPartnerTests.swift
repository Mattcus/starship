import Foundation
import Testing
@testable import Starship

/// His wife in the Quarters (Phase 5, slice D).
struct QuartersPartnerTests {
    // Made by the server's own rules (quarters.partner_json and partner_pressing) on 7 Dec 2026, a wet Friday ahead.
    static let screenJSON = #"""
    {"date": "2026-12-07", "pressing": [{"key": "datenight-1", "section": "partner", "kind": "datenight", "id": 1, "title": "Plan a date night", "person": "Mia", "due": "2026-11-21", "when": "Every fortnight", "overdue": false, "starts": "2026-11-21"}], "admin": [], "kinds": [], "partner": {"person": {"id": 1, "client_id": "", "name": "Mia", "circle": "partner", "relationship": "", "catchup_days": 0, "catchup": "No rhythm", "last_in_touch": null, "in_touch": "Not logged yet", "catchup_due": false, "birthday": null, "next_birthday": "", "gifts": [{"id": 1, "client_id": "", "text": "Linen scarf", "price_cents": null, "link": "", "status": "idea"}], "notes": "", "datenight_days": 14, "break_days": 61}, "datenight": [{"days": 0, "label": "No rhythm"}, {"days": 7, "label": "Every week"}, {"days": 14, "label": "Every fortnight"}, {"days": 21, "label": "Every 3 weeks"}, {"days": 30, "label": "Every month"}], "breaks": [{"days": 0, "label": "No rhythm"}, {"days": 30, "label": "Every month"}, {"days": 61, "label": "Every 2 months"}, {"days": 91, "label": "Every 3 months"}, {"days": 182, "label": "Every 6 months"}], "ideas": [{"id": 2, "client_id": "i2", "for_whom": "date", "text": "Cooking class", "setting": "indoor", "cost": 2, "notes": "", "last_used": null}, {"id": 1, "client_id": "i1", "for_whom": "date", "text": "Picnic at the gardens", "setting": "outdoor", "cost": 1, "notes": "", "last_used": null}], "datenight_days": 14, "break_days": 61, "last_date": null, "date_words": "No date night logged yet", "date_due": true, "planned": null, "evening": {"date": "2026-12-11", "words": "Friday night", "weather": "Showers, 11°, 70% rain", "outdoor": false}, "picks": [{"id": 2, "client_id": "i2", "for_whom": "date", "text": "Cooking class", "setting": "indoor", "cost": 2, "notes": "", "last_used": null}], "break_planned": null, "break_words": "No break day planned yet", "break_due": false}, "generated_at": "2026-12-06T22:00:00+00:00"}
    """#

    static func screen() throws -> QuartersScreen {
        try APIClient.decoder.decode(QuartersScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func partnerDecodes() throws {
        let partner = try #require(try Self.screen().partner)
        let her = try #require(partner.person)
        #expect(her.name == "Mia" && her.circle == "partner" && her.datenightDays == 14 && her.breakDays == 61)
        #expect(her.gifts.first?.text == "Linen scarf")
        #expect(partner.dateDue == true && partner.planned == nil && partner.breakDue == false)
        #expect(partner.evening == FreeEvening(date: "2026-12-11", words: "Friday night", weather: "Showers, 11°, 70% rain", outdoor: false))
        #expect(partner.picks?.map(\.text) == ["Cooking class"])  // the picnic waits for a dry day
        #expect(partner.ideas.count == 2 && partner.datenight.count == 5 && partner.breaks.count == 5)
    }

    @Test func pressingAsksGently() throws {
        let item = try #require(try Self.screen().pressing.first)
        #expect(item.section == "partner" && item.kind == "datenight" && !item.overdue)
        #expect(QuartersRoomView.symbol(item) == "heart.fill")
    }

    @Test func beforeSheIsAddedThereAreStillChoices() throws {
        let json = #"{"person": null, "datenight": [{"days": 14, "label": "Every fortnight"}], "breaks": [], "ideas": []}"#
        let partner = try APIClient.decoder.decode(QuartersPartner.self, from: Data(json.utf8))
        #expect(partner.person == nil && partner.evening == nil && partner.picks == nil)
    }

    @Test func anIdeaEncodesTheWayTheShipReadsIt() throws {
        var idea = IdeaRecord.blank(for: "date")
        idea.text = "Night market"
        idea.cost = 0
        let json = try #require(try JSONSerialization.jsonObject(with: AppModel.encode(idea) ?? Data()) as? [String: Any])
        #expect(json["for_whom"] as? String == "date" && json["setting"] as? String == "either" && json["cost"] as? Int == 0)
        #expect(idea.costLabel == "Free" && QuartersPartnerView.symbol("outdoor") == "leaf")
    }

    @Test func herRhythmsEncode() throws {
        let her = PersonRecord.blank(circle: "partner")
        let json = try #require(try JSONSerialization.jsonObject(with: AppModel.encode(her) ?? Data()) as? [String: Any])
        #expect(json["circle"] as? String == "partner" && json["datenight_days"] as? Int == 14 && json["break_days"] as? Int == 61)
    }
}
