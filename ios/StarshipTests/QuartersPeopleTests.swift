import Foundation
import Testing
@testable import Starship

/// The Quarters' family and friends (Phase 5, slice C).
struct QuartersPeopleTests {
    // Made by the server's own rules (quarters.people_json and pressing) on 7 Dec 2026.
    static let screenJSON = #"""
    {"date": "2026-12-07", "pressing": [{"key": "person-1", "section": "people", "kind": "catchup", "id": 1, "title": "Catch up with Tom", "person": "Brother", "due": "2026-11-28", "when": "In touch 4 weeks ago", "overdue": false, "starts": "2026-11-28"}, {"key": "gathering-1", "section": "people", "kind": "gathering", "id": 1, "title": "Family dinner", "person": "", "due": "2026-12-08", "when": "Tomorrow at 6:30 pm", "overdue": false, "starts": "2026-12-06"}, {"key": "keydate-1", "section": "people", "kind": "birthday", "id": 1, "title": "Tom's birthday", "person": "1 gift idea", "due": "2026-12-15", "when": "In 8 days (15 Dec) · turning 36", "overdue": false, "starts": "2026-12-01"}], "admin": [], "kinds": [], "people": {"people": [{"id": 2, "client_id": "p2", "name": "Sam", "circle": "friend", "relationship": "", "catchup_days": 0, "catchup": "No rhythm", "last_in_touch": null, "in_touch": "Not logged yet", "catchup_due": false, "birthday": null, "next_birthday": "", "gifts": [], "notes": ""}, {"id": 1, "client_id": "p1", "name": "Tom", "circle": "family", "relationship": "Brother", "catchup_days": 21, "catchup": "Every 3 weeks", "last_in_touch": "2026-11-07", "in_touch": "In touch 4 weeks ago", "catchup_due": true, "birthday": {"month": 12, "day": 15, "year": 1990}, "next_birthday": "In 8 days (15 Dec) · turning 36", "gifts": [{"id": 1, "client_id": "g1", "text": "Book", "price_cents": 3000, "link": "", "status": "idea"}], "notes": ""}], "dates": [{"id": 1, "client_id": "", "kind": "birthday", "title": "Tom's birthday", "own_title": "", "person": "1", "person_name": "Tom", "month": 12, "day": 15, "year": 1990, "warn_days": 14, "next": "2026-12-15", "days_away": 8, "when": "In 8 days (15 Dec) · turning 36", "done": false, "gift_ideas": 1, "notes": ""}, {"id": 2, "client_id": "k1", "kind": "anniversary", "title": "Our anniversary", "own_title": "Our anniversary", "person": null, "person_name": "", "month": 2, "day": 14, "year": 2018, "warn_days": 14, "next": "2027-02-14", "days_away": 69, "when": "In 69 days (14 Feb) · 9 years", "done": false, "gift_ideas": 0, "notes": ""}], "gatherings": [{"id": 1, "client_id": "d1", "title": "Family dinner", "on": "2026-12-08", "at_time": "18:30", "place": "", "people": ["1"], "names": ["Tom"], "guests": [{"name": "Tom", "bringing": "Dessert"}], "notes": "", "status": "planned", "when": "Tomorrow at 6:30 pm"}], "catchup": [{"days": 0, "label": "No rhythm"}, {"days": 7, "label": "Every week"}, {"days": 14, "label": "Every fortnight"}, {"days": 21, "label": "Every 3 weeks"}, {"days": 30, "label": "Every month"}, {"days": 61, "label": "Every 2 months"}, {"days": 91, "label": "Every 3 months"}, {"days": 182, "label": "Every 6 months"}], "date_kinds": [{"key": "birthday", "label": "Birthday"}, {"key": "anniversary", "label": "Anniversary"}, {"key": "other", "label": "Other"}]}, "generated_at": "2026-12-06T22:00:00+00:00"}
    """#

    static func screen() throws -> QuartersScreen {
        try APIClient.decoder.decode(QuartersScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func peopleDecode() throws {
        let people = try #require(try Self.screen().people)
        #expect(people.people.map(\.name) == ["Sam", "Tom"])
        let tom = people.people[1]
        #expect(tom.catchupDue && tom.birthday == Birthday(month: 12, day: 15, year: 1990) && tom.gifts.first?.text == "Book")
        #expect(people.dates.first?.person == "1" && people.dates.first?.pressing == true)
        #expect(people.dates.last?.pressing == false)  // February: not yet
        #expect(people.gatherings.first?.guests == [Guest(name: "Tom", bringing: "Dessert")] && people.gatherings.first?.people == ["1"])
        #expect(people.catchup.count == 8)
    }

    @Test func pressingCarriesPeople() throws {
        let screen = try Self.screen()
        #expect(screen.pressing.map(\.kind) == ["catchup", "gathering", "birthday"])
        #expect(screen.pressing.allSatisfy { !$0.overdue })  // gentle: never red
    }

    @Test func anOlderCacheStillDecodes() throws {
        let screen = try APIClient.decoder.decode(QuartersScreen.self, from: Data(QuartersHomeTests.screenJSON.utf8))
        #expect(screen.people == nil)
    }

    @Test func personDetailReadsPlainly() throws {
        let tom = try #require(try Self.screen().people?.people.last)
        #expect(QuartersPeopleView.personDetail(tom) == "Brother · In touch 4 weeks ago · Every 3 weeks · Birthday 15 Dec")
    }

    @Test func aPersonEncodesTheWayTheShipReadsIt() throws {
        var person = PersonRecord.blank(circle: "friend")
        person.name = "Lucy"
        person.catchupDays = 30
        person.birthday = Birthday(month: 2, day: 29, year: nil)
        person.gifts = [.blank("Candle")]
        let json = try #require(try JSONSerialization.jsonObject(with: AppModel.encode(person) ?? Data()) as? [String: Any])
        #expect(json["catchup_days"] as? Int == 30 && json["circle"] as? String == "friend")
        let birthday = try #require(json["birthday"] as? [String: Any])
        #expect(birthday["month"] as? Int == 2 && birthday["day"] as? Int == 29 && birthday["year"] == nil)
        let gift = try #require((json["gifts"] as? [[String: Any]])?.first)
        #expect(gift["text"] as? String == "Candle" && gift["client_id"] is String)
    }

    @Test func upsertMatchesByClientIdOrId() {
        var rows = [PersonRecord.blank(circle: "family")]
        var edited = rows[0]
        edited.name = "Mum"
        QuartersPeopleView.upsert(&rows, edited)
        #expect(rows.count == 1 && rows[0].name == "Mum")
        QuartersPeopleView.upsert(&rows, .blank(circle: "friend"))
        #expect(rows.count == 2)
    }

    @Test func clockIsTwentyFourHour() {
        let date = QuartersDay.calendar.date(bySettingHour: 18, minute: 5, second: 0, of: .now)!
        #expect(GatheringEditor.clock(date) == "18:05")
    }
}
