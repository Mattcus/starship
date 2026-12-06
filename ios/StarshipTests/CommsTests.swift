import Foundation
import Testing
@testable import Starship

@MainActor
struct CommsTests {
    private func screen() throws -> CommsScreen {
        try APIClient.decoder.decode(CommsScreen.self, from: Data(#"""
        {"today":"2026-12-06","officer":{"id":2,"name":"Clara","role":"Publicist","seat":"comms_officer","color":"#F55C9B"},
         "channels":[{"id":1,"name":"Instagram","kind":"social","side":"personal","link":"","cadence":"twice_weekly","cadence_label":"2 a week",
           "status":"active","position":0,"posted_this_week":1,"planned_this_week":1,"per_week":2,"last_posted_on":"2026-12-05"},
          {"id":4,"name":"Flammington Studios blog","kind":"blog","side":"business","link":"","cadence":"monthly","cadence_label":"Monthly",
           "status":"paused","position":1,"posted_this_week":0,"planned_this_week":0,"per_week":null,"last_posted_on":null}],
         "removed":[{"id":2,"name":"YouTube"}],
         "ideas":[{"id":9,"title":"Studio tour","notes":"","caption":"","status":"idea","side":"business","channel_id":null,"channel":null,
           "channel_kind":null,"group_id":null,"also_on":[],"planned_on":null,"posted_on":null,"post_url":"","origin":"crew:Clara","created_at":null}],
         "calendar":[
          {"id":5,"title":"Teaser","notes":"","caption":"","status":"ready","side":"personal","channel_id":1,"channel":"Instagram","channel_kind":"social",
           "group_id":3,"also_on":["YouTube"],"planned_on":"2026-12-06","posted_on":null,"post_url":"","origin":"typed","created_at":null},
          {"id":6,"title":"Write-up","notes":"","caption":"","status":"idea","side":"personal","channel_id":1,"channel":"Instagram","channel_kind":"social",
           "group_id":null,"also_on":[],"planned_on":null,"posted_on":null,"post_url":"","origin":"typed","created_at":null},
          {"id":7,"title":"Old one","notes":"","caption":"Hi","status":"posted","side":"business","channel_id":4,"channel":"Flammington Studios blog",
           "channel_kind":"blog","group_id":null,"also_on":[],"planned_on":"2026-12-01","posted_on":"2026-12-01","post_url":"","origin":"typed","created_at":null}],
         "excursions":[{"id":3,"title":"Games Week mixer","kind":"event","date":"2026-12-10","reason":"Studio leads attend.","who":"Sam Lee",
           "topic":"Bravado Score","stage":"Found"}],
         "content_day":null,"kinds":{},"sides":{},"cadences":{}}
        """#.utf8))
    }

    @Test func theRoomDecodesAndGroupsTheCalendar() throws {
        let screen = try screen()
        #expect(screen.officer?.name == "Clara" && screen.removed.first?.name == "YouTube")
        let groups = Comms.grouped(screen.calendar, today: screen.today)
        #expect(groups.map(\.title) == ["Today", "No date yet", "Posted lately"])
        #expect(Comms.filter(screen.calendar, side: "business").map(\.id) == [7])
        #expect(Comms.pace(screen.channels[0]) == "1 of 2 this week" && Comms.pace(screen.channels[1]) == "Paused")
        #expect(CommsWords.origin("crew:Clara") == "from Clara" && CommsWords.origin("typed") == nil)
    }

    @Test func aPostStepsAlongAndEditsApplyLocally() throws {
        var screen = try screen()
        #expect(Comms.next("idea") == "drafting" && Comms.next("ready") == "posted" && Comms.next("posted") == nil)
        screen.apply(PostEdit(status: "posted"), to: 5)
        #expect(screen.post(5)?.postedOn == "2026-12-06")
        screen.apply(PostEdit(clearDate: true), to: 5)
        #expect(screen.post(5)?.plannedOn == nil)
        screen.apply(PostEdit(status: "dismissed"), to: 9)
        #expect(screen.ideas.isEmpty)
        let added = screen.adding(NewIdea(title: "From the inbox", origin: "inbox:4"), localId: -1)
        #expect(added.ideas.first?.title == "From the inbox")
    }

    @Test func clearingADateSendsAnExplicitNull() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        let clear = String(decoding: try encoder.encode(PostEdit(clearDate: true)), as: UTF8.self)
        #expect(clear == #"{"planned_on":null}"#)
        let status = String(decoding: try encoder.encode(PostEdit(status: "ready")), as: UTF8.self)
        #expect(status == #"{"status":"ready"}"#)
    }
}
