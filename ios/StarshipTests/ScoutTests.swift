import Foundation
import Testing
@testable import Starship

@MainActor
struct ScoutTests {
    @Test func theWeekDecodes() throws {
        let digest = try APIClient.decoder.decode(ScoutDigest.self, from: Data(#"""
        {"scout":{"id":4,"name":"Juno","role":"Opportunities Officer","seat":"scout","color":"#ACA0C3","avatar_spec":{}},
         "week_of":"2026-12-06","open":8,"new_this_week":2,"closing":[5],
         "picks":[{"id":5,"title":"Steady contract","organisation":"","type":"job","fit":80,"dates":[{"label":"Closes","date":"2026-12-11","days":2}],
           "phone_stage":"shortlisted","follow_up_due":false,"reason":"Anchor income · fit 80","anchor":true,"new_this_week":false,"closes_this_week":true}]}
        """#.utf8))
        #expect(digest.scout?.name == "Juno" && digest.picks.first?.anchor == true && digest.picks.first?.closesThisWeek == true)
        #expect(ScoutWords.week(digest).hasPrefix("Week of 6 Dec") && ScoutWords.week(digest).hasSuffix("2 new"))
        let empty = try APIClient.decoder.decode(ScoutDigest.self, from: Data(#"""
        {"scout":null,"week_of":"2026-12-06","open":0,"new_this_week":0,"closing":[],"picks":[]}
        """#.utf8))
        #expect(empty.scout == nil && ScoutWords.week(empty).hasSuffix("nothing new yet"))
    }

    @Test func aNameIsTrimmedAndNeeded() {
        #expect(ScoutWords.name("  Juno \n") == "Juno")
        #expect(ScoutWords.name("   ") == nil)
        #expect(ScoutWords.title("Juno") == "Juno's picks")
    }
}
