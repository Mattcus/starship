import Foundation
import Testing
@testable import Starship

struct DayContextTests {
    private let sample = #"""
    {"date":"2026-12-07","local_time":"2026-12-07T08:30:00+11:00",
     "day_type":{"key":"office","label":"Office day","source":"calendar","reason":"BRX 9 am–5:30 pm"},
     "segment":{"key":"commute","label":"Commute","start":"2026-12-06T21:15:00+00:00","end":"2026-12-06T22:00:00+00:00"},
     "next_segment":{"key":"work","label":"Work hours","start":"2026-12-06T22:00:00+00:00","end":"2026-12-07T01:30:00+00:00"},
     "segments":[],"work_hours":null,"quiet":false,
     "tracks":{"day_job":"off","creative":"on","life":"low"},
     "overrides":[{"key":"day_off","label":"Not working today","active":false},{"key":"sick","label":"Sick","active":false}]}
    """#

    private func decode() throws -> DayContext {
        try APIClient.decoder.decode(DayContext.self, from: Data(sample.utf8))
    }

    @Test func decodesAndFindsTheSegmentForNow() throws {
        let context = try decode()
        #expect(context.dayType.label == "Office day")
        #expect(context.tracks["creative"] == "on")
        let onTrain = try #require(ServerDate.parse("2026-12-07T08:40:00+11:00"))
        #expect(context.segment(at: onTrain)?.key == "commute")
        let atDesk = try #require(ServerDate.parse("2026-12-07T09:10:00+11:00"))
        #expect(context.segment(at: atDesk)?.key == "work")      // a cached copy still knows what comes next
        let evening = try #require(ServerDate.parse("2026-12-07T19:00:00+11:00"))
        #expect(context.segment(at: evening) == nil)              // too stale to say
    }

    @Test func onlyTodaysContextCounts() throws {
        let context = try decode()
        #expect(context.isToday(at: try #require(ServerDate.parse("2026-12-07T23:30:00+11:00"))))
        #expect(!context.isToday(at: try #require(ServerDate.parse("2026-12-08T00:30:00+11:00"))))
    }

    @Test func choosingAnOverrideShowsAtOnceAndCanBeUndone() throws {
        var context = try decode()
        let sick = try #require(context.overrides.first { $0.key == "sick" })
        context.choose(sick)
        #expect(context.dayType.key == "sick" && context.dayType.source == "override")
        #expect(context.overrides.filter(\.active).map(\.key) == ["sick"])
        context.choose(nil)
        #expect(context.dayType.source == "calendar" && context.overrides.allSatisfy { !$0.active })
    }
}
