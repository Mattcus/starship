import Foundation
import Testing
@testable import Starship

/// Goal rewards (Phase 5, slice I).
struct RewardsTests {
    // Made by the server's own rules (rewards.screen) on 7 Dec 2026: the EP quest finished, a goal achieved and a
    // 7-day streak, so three unlocks (a plant placed in the Gym, a lamp put away, the captain's hat); treats on, with
    // headphones waiting on a quest and $300 spare this month.
    static let screenJSON = #"""
    {"today": "2026-12-07", "counts": {"trophies": 2, "badges": 1, "new": 3}, "trophies": [{"id": 3, "key": "quest:1", "kind": "trophy", "tier": "gold", "title": "Finish the EP", "detail": "Finished the main quest", "room": "studio", "earned_on": "2026-12-07", "seen": false, "unlock": {"key": "decor:lamp", "label": "Floor lamp"}}, {"id": 2, "key": "habit:1:7", "kind": "badge", "tier": "bronze", "title": "7 in a row", "detail": "Stretch, 7 times in a row", "room": "bridge", "earned_on": "2026-12-07", "seen": false, "unlock": {"key": "avatar:headwear:captain", "label": "Captain's hat"}}, {"id": 1, "key": "goal:1", "kind": "trophy", "tier": "gold", "title": "Run 10k", "detail": "Goal achieved", "room": "bridge", "earned_on": "2026-12-07", "seen": false, "unlock": {"key": "decor:plant", "label": "Potted plant"}}], "unlocks": [{"key": "decor:plant", "kind": "decor", "part": "", "option": "", "label": "Potted plant", "room": "gym", "earned_on": "2026-12-07"}, {"key": "avatar:headwear:captain", "kind": "avatar", "part": "headwear", "option": "captain", "label": "Captain's hat", "room": "", "earned_on": "2026-12-07"}, {"key": "decor:lamp", "kind": "decor", "part": "", "option": "", "label": "Floor lamp", "room": "", "earned_on": "2026-12-07"}], "next_unlock": {"key": "avatar:collarColor:silver", "kind": "avatar", "label": "Silver top"}, "decor_per_room": 2, "rooms": [{"key": "bridge", "name": "Bridge"}, {"key": "navigation", "name": "Navigation"}, {"key": "studio", "name": "Studio"}, {"key": "gym", "name": "Gym"}], "treats_on": true, "treats": [{"id": 1, "client_id": "t1", "title": "New headphones", "for_kind": "quest", "for_id": 2, "for_title": "Write the album", "cost_cents": 25000, "status": "waiting", "earned_on": null, "had_on": null, "budget_fits": true, "budget_words": "Fits: $300 spare this month"}], "budget": {"income_cents": 40000, "set_aside_cents": 10000, "had_cents": 0, "spare_cents": 30000}, "quests": [{"id": 2, "title": "Write the album"}], "goals": []}
    """#

    static let roomJSON = #"""
    {"key": "gym", "name": "Gym", "position": 6, "state": "dimmed", "crew_seat": "coach", "crew": null, "theme": {"colour": "#F5733D", "art": "placeholder"}, "modules": ["setup"], "setup_status": "not_started", "updated_at": "2026-12-07T08:51:29.260956+00:00", "glance": {"highlights": [], "line": "Set up your training plan", "detail": "With Rafe in chat, or start simple", "badge": 0}, "note": null, "decor": [{"key": "plant", "spot": 0}]}
    """#

    static func screen() throws -> RewardsScreen {
        try APIClient.decoder.decode(RewardsScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func screenDecodes() throws {
        let screen = try Self.screen()
        #expect(screen.counts.trophies == 2 && screen.counts.badges == 1 && screen.counts.new == 3)
        let first = try #require(screen.trophies.first)
        #expect(first.title == "Finish the EP" && first.tier == "gold" && first.symbol == "trophy.fill" && first.unlock?.label == "Floor lamp")
        #expect(first.earnedWords.hasPrefix("Earned 7 Dec"))
        #expect(screen.trophies[1].kind == "badge" && screen.trophies[1].symbol == "rosette")
        #expect(screen.decorations.map(\.decor) == ["plant", "lamp"] && screen.looks.map(\.label) == ["Captain's hat"])
        #expect(screen.unlockedLooks == ["headwear:captain"] && screen.nextUnlock?.label == "Silver top")
        #expect(screen.roomName("gym") == "Gym" && screen.pieces(in: "gym", except: "decor:lamp") == 1)
        let treat = try #require(screen.treats.first)
        #expect(treat.forTitle == "Write the album" && treat.budgetFits == true && treat.budgetWords == "Fits: $300 spare this month")
        #expect(treat.statusWords == "When you finish Write the album" && screen.budget?.spareCents == 30000)
    }

    @Test func placingAndSeeingChangeTheScreenAtOnce() throws {
        var screen = try Self.screen()
        screen.place("decor:lamp", in: "gym")
        #expect(screen.pieces(in: "gym", except: "") == 2)
        screen.place("decor:plant", in: "")
        #expect(screen.decorations.first?.room == "")
        screen.markSeen()
        #expect(screen.counts.new == 0 && screen.trophies.allSatisfy(\.seen))
    }

    @Test func roomsCarryTheirDecorations() throws {
        let room = try APIClient.decoder.decode(RoomSummary.self, from: Data(Self.roomJSON.utf8))
        #expect(room.decor == [RoomDecor(key: "plant", spot: 0)])
    }

    @Test func treatBodySendsOnlyWhatsEditable() {
        var treat = TreatRecord.blank()
        treat.title = "Synth"
        treat.forKind = "other"
        treat.forId = 4
        treat.forTitle = "Play a gig"
        #expect(treat.body.forId == nil && treat.body.status == "waiting")
        treat.status = "earned"
        #expect(treat.statusWords == "Earned. Treat yourself")
    }

    @Test func trophyLooksAreNeverRandomButStillDraw() {
        #expect(AvatarPart.headwear.isReward("crown") && !AvatarPart.headwear.isReward("cap"))
        #expect(!AvatarPart.headwear.everydayKeys.contains("crown") && AvatarPart.headwear.keys.contains("crown"))
        var generator = SeededGenerator(seed: 42)
        for _ in 0..<200 {
            let look = AvatarSpec.random(using: &generator)
            for part in AvatarPart.allCases { #expect(!part.isReward(look[part] ?? "")) }
        }
        var worn = AvatarSpec()
        worn.headwear = "crown"
        #expect(worn.resolved(seed: 3).headwear == "crown")
    }
}
