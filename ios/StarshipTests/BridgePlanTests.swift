import Foundation
import Testing
@testable import Starship

struct BridgePlanTests {
    @Test func bridgeDecodesTopThreeInboxAndBrief() throws {
        let json = #"""
        {"date":"2026-12-06","now":{"mode":"free","headline":"Free"},"free_minutes_today":240,"commitments":[],"goals":[],
         "crew_notes":[],"crew_activity":[],"approvals_pending":0,
         "top_three":[{"key":"mission-83","kind":"mission","track":"creative","title":"Score V1","detail":"Bravado Score","room":"studio","mission_id":83,"quest_id":3,"score":105.0}],
         "up_next":[{"mission_id":84,"title":"Score V2","quest":"Bravado Score","quest_id":3,"detail":"","room":"studio"}],
         "brief":{"date":"2026-12-06","summary":"2 active projects","crew_notes":[{"speaker":"Eleanor","message":"Score first."}],
                  "events_today":[{"title":"Swim","start_at":"2026-12-06T10:00:00+11:00"}]},
         "inbox":[{"id":2,"text":"Pay the water bill $84","status":"open","room":"vault","project":"","created_at":"2026-12-05T14:50:00+00:00"}],
         "inbox_open":1,"projects":[{"id":3,"title":"Bravado Score"}]}
        """#
        let bridge = try APIClient.decoder.decode(BridgeResponse.self, from: Data(json.utf8))
        #expect(bridge.topThree?.first?.missionId == 83)
        #expect(bridge.upNext?.first?.title == "Score V2")
        #expect(bridge.brief?.eventsToday.first?.startAt != nil)
        #expect(bridge.inbox?.first?.room == "vault")
        #expect(bridge.projects?.count == 1)
    }

    @Test func aBridgeCachedByAnOlderBuildStillOpens() throws {
        let old = #"{"date":"2026-12-05","now":{"mode":"free","headline":"Free"},"commitments":[],"goals":[],"crew_notes":[],"crew_activity":[],"approvals_pending":0}"#
        let bridge = try APIClient.decoder.decode(BridgeResponse.self, from: Data(old.utf8))
        #expect(bridge.topThree == nil && bridge.inbox == nil && bridge.context == nil)
    }

    @Test func captureBodyUsesSnakeCaseForTheServer() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        let text = String(decoding: try encoder.encode(CaptureBody(text: "Buy milk", clientId: "abc")), as: UTF8.self)
        #expect(text.contains("\"client_id\":\"abc\""))
    }
}
