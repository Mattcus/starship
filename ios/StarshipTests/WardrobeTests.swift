import Foundation
import Testing
@testable import Starship

@MainActor
struct WardrobeTests {
    private func screen(counts: String = #""suggested":1,"tagging":1"#) throws -> WardrobeScreen {
        try APIClient.decoder.decode(WardrobeScreen.self, from: Data("""
        {"stylist":{"id":7,"name":"Sasha","role":"Stylist","seat":"stylist","color":"#D65CF5"},
         "items":[{"id":1,"client_id":"a","name":"Navy wool jumper","photo":"api/v2/wardrobe/photos/x.jpg","layer":"top","layer_label":"Tops",
                   "category":"jumper","category_label":"Jumper","colours":["navy"],"warmth":4,"formality":2,"rain_ok":false,"seasons":[],
                   "comfort":5,"favourite":false,"status":"available","status_label":"Ready to wear","tag_state":"suggested","notes":"",
                   "suggested_by_ai":true},
                  {"id":2,"client_id":"b","name":"New piece","photo":"api/v2/wardrobe/photos/y.jpg","layer":"","layer_label":"Not sorted yet",
                   "category":"","category_label":"","colours":[],"warmth":null,"formality":null,"rain_ok":false,"seasons":[],
                   "comfort":null,"favourite":false,"status":"available","status_label":"Ready to wear","tag_state":"needs_tags","notes":""}],
         "removed":[],"counts":{"total":2,"available":2,"wash":0,"needs_tags":2,\(counts)},"pick":null,"wishlist":[],
         "layers":{"top":"Tops"},"categories":{"top":{"jumper":"Jumper"}},"colours":{"navy":"Navy"},"seasons":{"winter":"Winter"},
         "statuses":{"available":"Ready to wear"}}
        """.utf8))
    }

    @Test func suggestedTagsDecodeAndOpenAsSomethingToAccept() throws {
        let screen = try screen()
        #expect(screen.counts.suggested == 1 && screen.counts.tagging == 1)
        let jumper = screen.items[0]
        #expect(jumper.isSuggested && jumper.isComplete && jumper.suggestedByAi == true && jumper.needsTags)
        #expect(PieceDraft(jumper).suggested)
        #expect(!PieceDraft(screen.items[1]).suggested && !screen.items[1].isComplete)
        // Saving the sheet sends the tags, which the ship takes as accepted; the tile shows it confirmed straight away.
        #expect(PieceDraft(jumper).preview(in: screen, id: 1).tagState == "confirmed")
    }

    @Test func anOlderCachedScreenWithoutTheNewCountsStillOpens() throws {
        let screen = try screen(counts: #""unused":0"#)
        #expect(screen.counts.suggested == nil && screen.items[1].suggestedByAi == nil)
    }

    @Test func acceptingSendsOnlyTheAcceptFlag() throws {
        let body = try JSONSerialization.jsonObject(with: JSONEncoder().encode(WardrobeItemEdit(accept: true))) as? [String: Any]
        #expect(body?.keys.sorted() == ["accept"])
    }
}

@MainActor
struct WeatherTests {
    @Test func theForecastDecodesAndReadsPlainly() throws {
        let forecast = try APIClient.decoder.decode(WeatherForecast.self, from: Data(#"""
        {"place":"Melbourne","date":"2026-12-07","season":"summer","available":true,"stale":false,"fetched_at":"2026-12-06T19:30:00+00:00",
         "note":"","today":{"date":"2026-12-07","label":"Showers","symbol":"cloud.sun.rain.fill","high":19,"low":12,"rain_chance":100,
         "rain_mm":2.6,"wind_kmh":32,"feels_morning":7,"feels_evening":10,"coldest_out":7,"warmest_out":12,"rain_out":22},
         "tomorrow":null,"hourly":[]}
        """#.utf8))
        let day = try #require(forecast.today)
        #expect(day.range == "12–19°")
        #expect(day.facts == ["Feels 7° heading out", "10° coming home", "22% rain while you're out", "Windy, 32 km/h"])
    }

    @Test func noForecastStillDecodes() throws {
        let forecast = try APIClient.decoder.decode(WeatherForecast.self, from: Data(#"""
        {"place":"Melbourne","date":"2026-12-07","season":"summer","available":false,"stale":false,"fetched_at":null,
         "note":"No forecast yet. Going by the season (summer).","today":null,"tomorrow":null,"hourly":[]}
        """#.utf8))
        #expect(forecast.today == nil && !forecast.note.isEmpty)
    }

    @Test func afterSevenItShowsTomorrow() throws {
        var forecast = try APIClient.decoder.decode(WeatherForecast.self, from: Data(#"""
        {"place":"Melbourne","date":"2026-12-07","season":"summer","available":true,"stale":false,"fetched_at":null,"note":"",
         "today":null,"tomorrow":null,"hourly":[]}
        """#.utf8))
        let day = WeatherDay(date: "2026-12-08", label: "Clear", symbol: "sun.max.fill", high: 25, low: 13, rainChance: 0, rainMm: 0,
                             windKmh: 10, feelsMorning: 14, feelsEvening: 22, coldestOut: 14, warmestOut: 24, rainOut: 0)
        forecast.tomorrow = day
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Australia/Melbourne")!
        let evening = calendar.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 20))!
        let morning = calendar.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 8))!
        #expect(forecast.showing(at: evening, calendar: calendar).title == "Tomorrow")
        #expect(forecast.showing(at: morning, calendar: calendar).title == "Today")
    }
}
