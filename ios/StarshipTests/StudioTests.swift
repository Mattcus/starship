import Foundation
import Testing
@testable import Starship

struct StudioTests {
    static let json = #"""
    {"id":1,"title":"Bravado Score","description":"","notes":"","status":"active","progress":0,"deadline":"2026-12-20","priority":"high",
     "quest_type":"main","room":"studio","track":"creative","key_info":[{"label":"Category","value":"Film score"}],
     "next_actions":[{"mission_id":1,"title":"Spot the cues","mission":"Score V1","due_date":null}],"missions_open":3,"missions_done":0,
     "missions":[
       {"id":1,"title":"Score V1","status":"todo","kind":"","description":"","due_date":null,"estimate_minutes":null,"position":0,
        "steps":[{"id":7,"title":"Spot the cues","done":false,"position":1},{"id":8,"title":"Write the main theme","done":false,"position":2}]},
       {"id":2,"title":"Final Mix","status":"todo","kind":"","description":"","due_date":"2026-12-18","estimate_minutes":90,"position":0,"steps":[]},
       {"id":3,"title":"Deliver stems","status":"todo","kind":"","description":"","due_date":null,"estimate_minutes":null,"position":0,"steps":[]}]}
    """#

    func project() throws -> ProjectDetail {
        try APIClient.decoder.decode(ProjectDetail.self, from: Data(Self.json.utf8))
    }

    @Test func decodesTheProjectScreen() throws {
        let project = try project()
        #expect(project.missions.map(\.title) == ["Score V1", "Final Mix", "Deliver stems"])
        #expect(project.missions[0].steps.count == 2)
        #expect(project.keyInfo.first?.value == "Film score")
        #expect(project.nextActions.first?.mission == "Score V1")
    }

    @Test func localEditsKeepCountsAndNextActionsRight() throws {
        var project = try project()
        project.setMission(1) { $0.steps[0].done = true }
        #expect(project.nextActions.first?.title == "Write the main theme")
        project.setMission(2) { $0.status = "done" }
        #expect(project.missionsDone == 1 && project.missionsOpen == 2)
        #expect(project.shownProgress == 33)
        project.appendMission(.local("Cue sheet"))
        #expect(project.missions.last?.isLocal == true && project.missionsOpen == 3)
        project.reorderMissions([3, 1])
        #expect(project.missions.map(\.title) == ["Deliver stems", "Score V1", "Final Mix", "Cue sheet"])
    }

    @Test func theEditedCopyRoundTripsThroughTheCache() throws {
        var project = try project()
        project.appendMission(.local("Cue sheet"))
        let body = try #require(ProjectDetail.cacheBody(project))
        let back = try APIClient.decoder.decode(ProjectDetail.self, from: body)
        #expect(back == project)
    }

    @Test func roomDetailCarriesTheNudge() throws {
        let json = #"""
        {"key":"studio","name":"Studio","state":"on","crew":null,"theme":null,"modules":[],
         "nudge":{"title":"Nothing scheduled today","quest":"Bravado Score","project_id":1,"mission_id":1,"mission":"Score V1",
                  "next_step":"Spot the cues","message":"Why not work on Bravado Score? Next up: Spot the cues.","free_minutes":240}}
        """#
        let room = try APIClient.decoder.decode(RoomDetail.self, from: Data(json.utf8))
        #expect(room.nudge?.projectId == 1)
        #expect(NudgeCard.free(240) == "4 h free" && NudgeCard.free(45) == "45 min free")
        #expect(ProjectRoute.id(from: ProjectRoute.value(for: 12)) == 12 && ProjectRoute.id(from: "event:1") == nil)
    }

    @Test func missionEditsOnlySendWhatChanged() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        let body = String(decoding: try encoder.encode(MissionEdit(clearDueDate: true)), as: UTF8.self)
        #expect(body == #"{"clear_due_date":true}"#)
        #expect(ProjectDates.deadline("2026-12-20", today: try #require(NavCalendar.date("2026-12-06"))) == "due 20 Dec · 14 days")
    }
}
