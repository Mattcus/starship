import Foundation
import Testing
@testable import Starship

/// Trips in the Quarters (Phase 5, slice F).
struct QuartersTripsTests {
    // Made by the server's own rules (quarters.trips_json) on 7 Dec 2026: Noosa in two days, a hot climate, the usual
    // packing list, one timed itinerary item waiting in Navigation, and Hobart in the past.
    static let screenJSON = #"""
    {"date": "2026-12-07", "pressing": [{"key": "trip-1", "section": "trips", "kind": "trip", "id": 1, "title": "5 bookings left for Noosa", "person": "", "due": "2026-12-09", "when": "In 2 days", "overdue": false, "starts": "2026-11-09"}, {"key": "packing-1", "section": "trips", "kind": "packing", "id": 1, "title": "Pack for Noosa", "person": "", "due": "2026-12-09", "when": "In 2 days \u00b7 8 to pack", "overdue": false, "starts": "2026-12-07"}], "admin": [], "kinds": [], "trips": {"trips": [{"id": 1, "client_id": "trip-1", "title": "Noosa", "place": "Noosa Heads", "starts": "2026-12-09", "ends": "2026-12-14", "nights": 5, "when": "In 2 days", "over": false, "budget_cents": 300000, "goal_id": 1, "saved_cents": 0, "climate": "hot", "wet": false, "near_home": false, "notes": "", "status": "planning", "spent_cents": 8500, "bookings": [{"id": 1, "client_id": "", "trip_id": 1, "kind": "booking", "title": "Flights", "done": true, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 2, "client_id": "", "trip_id": 1, "kind": "booking", "title": "Stay", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 3, "client_id": "", "trip_id": 1, "kind": "booking", "title": "Getting around", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 4, "client_id": "", "trip_id": 1, "kind": "booking", "title": "Activities", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 5, "client_id": "", "trip_id": 1, "kind": "booking", "title": "Travel insurance", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 6, "client_id": "", "trip_id": 1, "kind": "booking", "title": "Surf lesson", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": 8500, "ref": "SL-22", "notes": "", "block": null}], "packing": [{"id": 7, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Phone charger", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 8, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Toothbrush and toothpaste", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 9, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Medication", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 10, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Wallet and ID", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 11, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Sleepwear", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 12, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Underwear and socks", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 13, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Headphones", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 14, "client_id": "", "trip_id": 1, "kind": "packing", "title": "Sunglasses", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}], "itinerary": [{"id": 15, "client_id": "", "trip_id": 1, "kind": "itinerary", "title": "Fly out", "done": false, "on": "2026-12-09", "at_time": "07:15", "end_time": "09:30", "place": "", "cost_cents": null, "ref": "QF 610", "notes": "", "block": "proposed"}], "outfit": {"basis": "climate", "words": "Hot", "reason": "Warm out, up to 32\u00b0: keep it light", "warnings": [], "pieces": [{"id": 1, "name": "Navy tee", "slot": "Top"}, {"id": 6, "name": "Tan shorts", "slot": "Bottom"}, {"id": 10, "name": "White sneakers", "slot": "Shoes"}]}}], "past": [{"id": 2, "client_id": "trip-old", "title": "Hobart", "place": "", "starts": "2026-10-28", "ends": "2026-11-02", "nights": 5, "when": "28 Oct 2026", "over": true, "budget_cents": null, "goal_id": null, "saved_cents": null, "climate": "", "wet": false, "near_home": false, "notes": "", "status": "planning", "spent_cents": 0, "bookings": [{"id": 16, "client_id": "", "trip_id": 2, "kind": "booking", "title": "Flights", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 17, "client_id": "", "trip_id": 2, "kind": "booking", "title": "Stay", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 18, "client_id": "", "trip_id": 2, "kind": "booking", "title": "Getting around", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 19, "client_id": "", "trip_id": 2, "kind": "booking", "title": "Activities", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}, {"id": 20, "client_id": "", "trip_id": 2, "kind": "booking", "title": "Travel insurance", "done": false, "on": null, "at_time": "", "end_time": "", "place": "", "cost_cents": null, "ref": "", "notes": "", "block": null}], "packing": [], "itinerary": [], "outfit": null}], "usual": ["Phone charger", "Toothbrush and toothpaste", "Medication", "Wallet and ID", "Sleepwear", "Underwear and socks", "Headphones", "Sunglasses"], "climates": [{"key": "hot", "label": "Hot"}, {"key": "warm", "label": "Warm"}, {"key": "mild", "label": "Mild"}, {"key": "cold", "label": "Cold"}]}}
    """#

    static func screen() throws -> QuartersScreen {
        try APIClient.decoder.decode(QuartersScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func tripsDecode() throws {
        let trips = try #require(try Self.screen().trips)
        let noosa = try #require(trips.trips.first)
        #expect(noosa.title == "Noosa" && noosa.when == "In 2 days" && noosa.nights == 5 && noosa.summary == "Noosa Heads · In 2 days · 5 nights")
        #expect(noosa.bookings.first?.title == "Flights" && noosa.bookings.first?.done == true && noosa.bookings.count == 6)
        #expect(noosa.bookings.last?.costCents == 8500 && noosa.bookings.last?.ref == "SL-22")
        #expect(noosa.packing.count == trips.usual.count && noosa.goalId != nil && noosa.savedCents == 0 && noosa.spentCents == 8500)
        #expect(noosa.outfit?.words == "Hot" && noosa.outfit?.pieces.map(\.name).contains("Tan shorts") == true)
        #expect(trips.past.map(\.title) == ["Hobart"] && trips.climates.map(\.key) == ["hot", "warm", "mild", "cold"])
    }

    @Test func itineraryWords() throws {
        let item = try #require(try Self.screen().trips?.trips.first?.itinerary.first)
        #expect(item.block == "proposed" && item.atTime == "07:15")
        let detail = item.itineraryDetail
        #expect(detail.contains("9 Dec") && detail.hasSuffix("Waiting in Navigation"))
        #expect(detail.contains("7:15") && detail.contains("9:30"))
    }

    @Test func tripPressingOpensTrips() throws {
        let pressing = try Self.screen().pressing
        #expect(pressing.map(\.title) == ["5 bookings left for Noosa", "Pack for Noosa"])
        #expect(pressing.allSatisfy { $0.section == "trips" && !$0.overdue })
        #expect(QuartersRoomView.symbol(pressing[0]) == "airplane" && QuartersRoomView.symbol(pressing[1]) == "suitcase.fill")
    }

    @Test func aNewItemSendsItsTrip() throws {
        var item = TripItemRecord.blank(kind: "itinerary", trip: "trip-1", on: "2026-12-09")
        item.title = "Dinner"
        item.atTime = "19:00"
        let body = try #require(try JSONSerialization.jsonObject(with: AppModel.encode(item) ?? Data()) as? [String: Any])
        #expect(body["trip"] as? String == "trip-1" && body["at_time"] as? String == "19:00" && body["kind"] as? String == "itinerary")
        #expect(TripTime.string(try #require(TripTime.date("07:05"))) == "07:05")
    }

    @Test func aTripSurvivesTheCache() throws {
        let trips = try #require(try Self.screen().trips)
        let again = try APIClient.decoder.decode(QuartersTrips.self, from: AppModel.encode(trips) ?? Data())
        #expect(again.trips == trips.trips && again.usual == trips.usual)
    }
}
