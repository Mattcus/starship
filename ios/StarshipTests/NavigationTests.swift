import Foundation
import Testing
@testable import Starship

struct NavigationTests {
    @Test func agendaDecodesEventsGhostsAndSegments() throws {
        let json = #"""
        {"start":"2026-12-07","ghosts_waiting":1,"calendar":{"configured":true,"last_synced_at":"2026-12-06T01:00:00+00:00"},
         "days":[{"date":"2026-12-07","day_type":{"key":"office","label":"Office day","reason":"BRX 9 am–5:30 pm"},
           "segments":[{"key":"work","label":"Work hours","start":"2026-12-06T22:00:00+00:00","end":"2026-12-07T06:30:00+00:00"}],
           "events":[{"id":10,"title":"BRX shift","start_at":"2026-12-06T22:00:00+00:00","end_at":"2026-12-07T06:30:00+00:00","all_day":false,
                      "calendar":"BRX","color":"","role":"day_job","room":"navigation","track":"day_job","project_id":null,"project":"","important":false}],
           "blocks":[{"id":20,"title":"Bravado Score: Score V1","start_at":"2026-12-07T07:00:00+00:00","end_at":"2026-12-07T08:30:00+00:00",
                      "status":"proposed","reason":"High priority project.","created_by":"Eleanor","project_id":1,"project":"Bravado Score",
                      "task_id":5,"room":"studio","track":"creative"}]}]}
        """#
        let agenda = try APIClient.decoder.decode(AgendaResponse.self, from: Data(json.utf8))
        #expect(agenda.ghostsWaiting == 1)
        #expect(agenda.days.first?.segments.first?.key == "work")
        #expect(agenda.days.first?.timedEvents.first?.track == "day_job")
        #expect(agenda.days.first?.blocks.first?.createdBy == "Eleanor")
    }

    @Test func overlappingItemsShareTheWidth() {
        let base = Date(timeIntervalSince1970: 1_800_000_000)
        func event(_ id: Int, _ startHour: Double, _ endHour: Double) -> TimelineItem {
            let start = base.addingTimeInterval(startHour * 3600), end = base.addingTimeInterval(endHour * 3600)
            let row = AgendaEvent(id: id, title: "\(id)", startAt: start, endAt: end, allDay: false, calendar: "", color: nil, role: "personal",
                                  room: "navigation", track: "life", projectId: nil, project: nil, important: false)
            return TimelineItem(kind: .event(row), start: start, end: end)
        }
        let laid = TimelineItem.arrange([event(1, 9, 17), event(2, 14, 18), event(3, 19, 20)])
        let byId = Dictionary(uniqueKeysWithValues: laid.map { ($0.id, $0) })
        #expect(byId["e1"]?.columns == 2 && byId["e2"]?.columns == 2)
        #expect(byId["e1"]?.column == 0 && byId["e2"]?.column == 1)
        #expect(byId["e3"]?.columns == 1 && byId["e3"]?.column == 0)
    }

    @Test func viewsStartOnTheRightDayInMelbourne() throws {
        let sunday = try #require(NavCalendar.date("2026-12-06"))
        #expect(NavCalendar.key(AgendaMode.week.start(for: sunday)) == "2026-12-06")   // the next seven days
        #expect(NavCalendar.key(AgendaMode.month.start(for: sunday)) == "2026-11-30")  // the Monday before the 1st
        #expect(NavCalendar.key(AgendaMode.day.step(sunday, by: 1)) == "2026-12-07")
        #expect(AgendaMode.month.days == 42)
    }

    @Test func pathsKeepTheirQueryString() throws {
        let url = APIClient.url(try #require(URL(string: "http://127.0.0.1:8090")), "api/v2/navigation?start=2026-12-06&days=7")
        #expect(url.absoluteString == "http://127.0.0.1:8090/api/v2/navigation?start=2026-12-06&days=7")
        #expect(EventRoute.id(from: EventRoute.value(for: 42)) == 42)
        #expect(EventRoute.id(from: "studio") == nil)
    }
}
