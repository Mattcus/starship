import Foundation
import Testing
@testable import Starship

/// The Library (Phase 5, slice H).
struct LibraryTests {
    // Made by the server's own rules (library.screen) on 7 Dec 2026 at 7 am: Piano with Iris's approved checklist,
    // level 1 ticked and one step of level 2, 25 min practice and a practice block waiting; Spanish with her card
    // waiting in chat; a course for Piano and a book on its own.
    static let screenJSON = #"""
    {"date": "2026-12-07", "skills": [{"id": 1, "client_id": "piano", "title": "Piano", "area": "Music", "why": "", "notes": "", "level": 1, "minutes_week": 120, "checklist": "set", "levels": [{"level": 1, "done": true, "steps": [{"id": 1, "client_id": "", "skill_id": 1, "level": 1, "title": "Level 1 step A", "done": true, "done_on": "2026-12-07", "by": "Iris"}, {"id": 2, "client_id": "", "skill_id": 1, "level": 1, "title": "Level 1 step B", "done": true, "done_on": "2026-12-07", "by": "Iris"}]}, {"level": 2, "done": false, "steps": [{"id": 3, "client_id": "", "skill_id": 1, "level": 2, "title": "Level 2 step A", "done": true, "done_on": "2026-12-07", "by": "Iris"}, {"id": 4, "client_id": "", "skill_id": 1, "level": 2, "title": "Level 2 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 3, "done": false, "steps": [{"id": 5, "client_id": "", "skill_id": 1, "level": 3, "title": "Level 3 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 6, "client_id": "", "skill_id": 1, "level": 3, "title": "Level 3 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 4, "done": false, "steps": [{"id": 7, "client_id": "", "skill_id": 1, "level": 4, "title": "Level 4 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 8, "client_id": "", "skill_id": 1, "level": 4, "title": "Level 4 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 5, "done": false, "steps": [{"id": 9, "client_id": "", "skill_id": 1, "level": 5, "title": "Level 5 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 10, "client_id": "", "skill_id": 1, "level": 5, "title": "Level 5 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 6, "done": false, "steps": [{"id": 11, "client_id": "", "skill_id": 1, "level": 6, "title": "Level 6 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 12, "client_id": "", "skill_id": 1, "level": 6, "title": "Level 6 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 7, "done": false, "steps": [{"id": 13, "client_id": "", "skill_id": 1, "level": 7, "title": "Level 7 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 14, "client_id": "", "skill_id": 1, "level": 7, "title": "Level 7 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 8, "done": false, "steps": [{"id": 15, "client_id": "", "skill_id": 1, "level": 8, "title": "Level 8 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 16, "client_id": "", "skill_id": 1, "level": 8, "title": "Level 8 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 9, "done": false, "steps": [{"id": 17, "client_id": "", "skill_id": 1, "level": 9, "title": "Level 9 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 18, "client_id": "", "skill_id": 1, "level": 9, "title": "Level 9 step B", "done": false, "done_on": null, "by": "Iris"}]}, {"level": 10, "done": false, "steps": [{"id": 19, "client_id": "", "skill_id": 1, "level": 10, "title": "Level 10 step A", "done": false, "done_on": null, "by": "Iris"}, {"id": 20, "client_id": "", "skill_id": 1, "level": 10, "title": "Level 10 step B", "done": false, "done_on": null, "by": "Iris"}]}], "next": {"level": 2, "done": false, "steps": [{"id": 3, "client_id": "", "skill_id": 1, "level": 2, "title": "Level 2 step A", "done": true, "done_on": "2026-12-07", "by": "Iris"}, {"id": 4, "client_id": "", "skill_id": 1, "level": 2, "title": "Level 2 step B", "done": false, "done_on": null, "by": "Iris"}]}, "practice": {"week": 25, "total": 25, "recent": [{"id": 1, "client_id": "p1", "on": "2026-12-07", "minutes": 25, "note": "Scales", "from": "log"}]}, "block": {"id": 1, "start_at": "2026-12-06T22:00:00+00:00", "end_at": "2026-12-06T22:30:00+00:00", "status": "proposed"}}, {"id": 2, "client_id": "spanish", "title": "Spanish", "area": "Languages", "why": "Trip to Spain", "notes": "", "level": 0, "minutes_week": 70, "checklist": "waiting", "levels": [], "next": null, "practice": {"week": 0, "total": 0, "recent": []}, "block": null}], "learning": [{"id": 1, "client_id": "l1", "skill_id": 1, "kind": "course", "title": "Pianote basics", "link": "https://example.com", "status": "doing", "percent": 30, "notes": ""}, {"id": 2, "client_id": "l2", "skill_id": null, "kind": "book", "title": "The Art of Learning", "link": "", "status": "want", "percent": null, "notes": ""}], "kinds": [{"key": "course", "label": "Course"}, {"key": "book", "label": "Book"}, {"key": "tutorial", "label": "Tutorial"}, {"key": "video", "label": "Video"}], "librarian": {"id": 2, "name": "Iris"}, "generated_at": "2026-12-06T20:00:00+00:00"}
    """#

    static func screen() throws -> LibraryScreen {
        try APIClient.decoder.decode(LibraryScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func screenDecodes() throws {
        let screen = try Self.screen()
        let piano = try #require(screen.skills.first)
        #expect(piano.title == "Piano" && piano.level == 1 && piano.checklist == "set" && piano.levels.count == 10)
        #expect(piano.next?.level == 2 && piano.next?.steps.first?.done == true && piano.levels[0].steps.first?.by == "Iris")
        #expect(piano.practice.week == 25 && piano.practiceWords == "25 of 120 min this week" && piano.practiceProgress > 0.2)
        #expect(piano.block?.status == "proposed" && piano.block?.words.hasSuffix("Waiting in Navigation") == true)
        #expect(screen.skills[1].checklist == "waiting" && screen.skills[1].why == "Trip to Spain" && screen.librarian?.name == "Iris")
        #expect(screen.learning.map(\.title) == ["Pianote basics", "The Art of Learning"])
    }

    @Test func tickingMovesTheLevelLikeTheShip() throws {
        var piano = try #require(try Self.screen().skills.first)
        let second = try #require(piano.levels[1].steps.last)
        piano.tick(second, done: true)
        #expect(piano.level == 2 && piano.next?.level == 3 && piano.levels[1].done)
        let first = try #require(piano.levels[0].steps.first)
        piano.tick(first, done: false)
        #expect(piano.level == 0 && piano.next?.level == 1)
        #expect(SkillRecord.level(of: []) == 0)
    }

    @Test func learningWords() throws {
        let screen = try Self.screen()
        #expect(screen.learning[0].detail(kinds: screen.kinds, skills: screen.skills) == "Course · 30% · Piano")
        #expect(screen.learning[1].detail(kinds: screen.kinds, skills: screen.skills) == "Book · Up next")
        #expect(screen.learning[1].symbol == "book.closed.fill")
    }

    @Test func whatThePhoneSends() throws {
        let step = SkillStep.blank(skill: "piano", level: 3)
        let data = try #require(AppModel.encode(step))
        let body = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(body["skill"] as? String == "piano" && body["level"] as? Int == 3 && body["client_id"] as? String == step.clientId)
        #expect(body["id"] == nil)  // left out, so the ship adds it
        let practice = PracticeBody(clientId: "p", skill: "1", on: "2026-12-07", minutes: 25, note: "")
        let practiceData = try #require(AppModel.encode(practice))
        let sent = try #require(try JSONSerialization.jsonObject(with: practiceData) as? [String: Any])
        #expect(sent["minutes"] as? Int == 25 && sent["on"] as? String == "2026-12-07")
    }
}
