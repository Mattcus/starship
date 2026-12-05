import Foundation
import Testing
@testable import Starship

struct DecodingTests {
    @Test func serverDatesWithAndWithoutOffsets() throws {
        let utc = try #require(ServerDate.parse("2026-12-05T01:00:00+00:00"))
        #expect(ServerDate.parse("2026-12-05T01:00:00") == utc)  // no offset means UTC
        #expect(ServerDate.parse("2026-12-05T12:00:00+11:00") == utc)
        #expect(ServerDate.parse("2026-12-05T01:00:00.250000+00:00") == utc.addingTimeInterval(0.25))
        #expect(ServerDate.parse("not a date") == nil)
    }

    @Test func roomDetailDecodesEachModuleAndFallsBackForUnknownOnes() throws {
        let json = """
        {"key":"studio","name":"Studio","state":"on","crew":{"id":1,"name":"Eleanor","role":"Project Lead","seat":"project_lead","color":"#AA5500"},
         "theme":{"colour":"#B05CF5","art":"placeholder"},
         "modules":[
           {"id":"quests","data":[{"id":2,"title":"JetLance","status":"active","quest_type":"main","progress_inside":40,"missions_open":3}]},
           {"id":"missions","data":[{"id":9,"title":"Fix the jump","status":"todo","due_date":"2026-12-04","quest_id":2,"quest_title":"JetLance"}]},
           {"id":"events","data":{"today":[{"id":1,"title":"Shift","calendar":"BRX","color":"","start_at":"2026-12-05T01:00:00+00:00","end_at":"2026-12-05T02:00:00+00:00","all_day":false,"room":"navigation","track":"day_job"}],"tomorrow":[]}},
           {"id":"brand_new_module","data":{"whatever":true}}
         ]}
        """
        let detail = try APIClient.decoder.decode(RoomDetail.self, from: Data(json.utf8))
        #expect(detail.modules.map(\.id) == ["quests", "missions", "events", "setup"])
        #expect(detail.crew?.name == "Eleanor")
        let ticked = detail.markingDone(9)
        guard case .missions(let missions) = ticked.modules[1] else { Issue.record("missions missing"); return }
        #expect(missions.first?.status == "done")
    }

    @Test func roomChangeOnlySendsWhatChanged() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = .sortedKeys
        let body = String(decoding: try encoder.encode(RoomChange(state: .dimmed)), as: UTF8.self)
        #expect(body == #"{"state":"dimmed"}"#)
    }
}
