import Foundation
import Testing
@testable import Starship

struct CarouselTests {
    private func melbourne(hour: Int) throws -> (Date, Calendar) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = try #require(TimeZone(identifier: "Australia/Melbourne"))
        let date = try #require(calendar.date(from: DateComponents(year: 2026, month: 12, day: 5, hour: hour, minute: 30)))
        return (date, calendar)
    }

    @Test(arguments: [(4, DayPart.night), (5, .morning), (11, .morning), (12, .day), (16, .day), (17, .evening), (20, .evening), (21, .night)])
    func timeOfDay(hour: Int, expected: DayPart) throws {
        let (date, calendar) = try melbourne(hour: hour)
        #expect(DayPart(date, calendar: calendar) == expected)
    }

    @Test func carouselDecodesHighlightsAndNowAndStillReadsOldCaches() throws {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let new = #"{"rooms":[{"key":"studio","name":"Studio","position":2,"state":"on","glance":{"line":"Next: Trailer","detail":"","badge":1,"highlights":[{"label":"Quest","value":"JetLance","symbol":"flag.fill","progress":40}]}}],"now":{"mode":"work","headline":"At work · until 5 pm","until":"2026-12-05T17:00:00+11:00"}}"#
        let body = try decoder.decode(CarouselResponse.self, from: Data(new.utf8))
        #expect(body.rooms[0].glance?.highlights?.first?.progress == 40)
        #expect(body.now?.symbol == "briefcase.fill")
        let before = try #require(ServerDate.parse("2026-12-05T16:59:00+11:00"))
        #expect(body.now?.isCurrent(at: before) == true)
        #expect(body.now?.isCurrent(at: before.addingTimeInterval(120)) == false)  // an old "at work" from the cache disappears

        let old = #"{"rooms":[{"key":"studio","name":"Studio","position":2,"state":"on","glance":{"line":"x","badge":0}}]}"#
        let cached = try decoder.decode(CarouselResponse.self, from: Data(old.utf8))
        #expect(cached.now == nil && cached.rooms[0].glance?.highlights == nil)
    }
}
