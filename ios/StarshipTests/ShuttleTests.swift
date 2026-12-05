import Foundation
import Testing
@testable import Starship

struct ShuttleTests {
    static let json = ##"""
    {"stages":[
      {"key":"found","label":"Found","open":true,"count":1,"items":[{"id":4,"title":"Animation callout","organisation":"ABC","type":"Freelance","fit":72,
        "dates":[{"label":"Closes","date":"2026-12-12","days":3}],"time":{"verdict":"fits","needed":4.0,"free":12.5},"phone_stage":"found",
        "follow_up_due":false,"days_waiting":null,"outcome_value_cents":null,"revisit_on":null,"has_pack":false}]},
      {"key":"shortlisted","label":"Shortlisted","open":true,"count":0,"items":[]},
      {"key":"sent","label":"Sent","open":true,"count":1,"items":[{"id":7,"title":"Festival grant","phone_stage":"sent","follow_up_due":true,"days_waiting":9}]},
      {"key":"won","label":"Won","open":false,"count":0,"items":[]}],
     "follow_ups":[7],"results":{"won":1,"rejected":2,"decided":3,"waiting":1,"win_rate":33}}
    """##

    @Test func theBoardDecodesFromTheShip() throws {
        let board = try APIClient.decoder.decode(ShuttleBoard.self, from: Data(Self.json.utf8))
        #expect(board.stages.map(\.key) == ["found", "shortlisted", "sent", "won"])
        #expect(board.stages[0].items[0].fit == 72 && board.stages[0].items[0].time?.verdict == "fits")
        #expect(board.followUps == [7] && board.results?.winRate == 33)
    }

    @Test func movingShowsAtOnceAndClearsTheFollowUp() throws {
        let board = try APIClient.decoder.decode(ShuttleBoard.self, from: Data(Self.json.utf8))
        let moved = board.moving(7, to: "won")
        #expect(moved.stages.first { $0.key == "sent" }?.count == 0)
        #expect(moved.stages.first { $0.key == "won" }?.items.first?.id == 7)
        #expect(moved.followUps.isEmpty)
        #expect(board.moving(999, to: "won") == board)  // unknown id: nothing changes
    }

    @Test func addingShowsInShortlistedUntilTheShipHasIt() throws {
        let board = try APIClient.decoder.decode(ShuttleBoard.self, from: Data(Self.json.utf8))
        var new = NewOpportunity()
        new.title = "Storyboard artist"
        let added = board.adding(new, localId: -5)
        let shortlisted = try #require(added.stages.first { $0.key == "shortlisted" })
        #expect(shortlisted.count == 1 && shortlisted.items[0].id == -5 && shortlisted.items[0].title == "Storyboard artist")
    }

    @MainActor @Test func routesAndWords() {
        #expect(OpportunityRoute.id(from: OpportunityRoute.value(12)) == 12)
        #expect(OpportunityRoute.id(from: "project:12") == nil)
        #expect(Pipeline.next(after: "drafting")?.to == "sent")
        #expect(Pipeline.next(after: "won") == nil)
        #expect(Pipeline.when(OpportunityDate(label: "Closes", date: "2026-12-10", days: 1)) == "Closes tomorrow")
        #expect(Pipeline.money(120000).contains("1,200"))
    }
}
