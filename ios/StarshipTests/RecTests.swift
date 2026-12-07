import Foundation
import Testing
@testable import Starship

/// The Rec Room (Phase 5, slice G).
struct RecTests {
    // Made by the server's own rules (rec.screen) on 7 Dec 2026 at 7 pm: Severance and a book on the go, Bluey and a
    // long focused film up next, Arrival finished at 5 stars, and the tracker's shelves with only a TMDB key.
    static let screenJSON = #"""
    {"date": "2026-12-07", "playing": [{"id": 1, "client_id": "s1", "kind": "show", "title": "Severance", "status": "playing", "minutes": 50, "sitting": 50, "episodes": 10, "season": 2, "episode": 3, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "S2 E3 of 10"}, {"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7"}], "next": [{"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": ""}, {"id": 4, "client_id": "", "kind": "film", "title": "Dune: Part Two", "status": "want", "minutes": 166, "sitting": 166, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "focused", "rating": null, "genres": ["Science Fiction"], "year": 2016, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": ""}], "history": [{"id": 5, "client_id": "", "kind": "film", "title": "Arrival", "status": "done", "minutes": 116, "sitting": 116, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": 5, "genres": ["Science Fiction"], "year": 2016, "linked": true, "started_on": null, "finished_on": "2026-12-07", "notes": "", "progress": ""}], "kinds": [{"key": "show", "label": "Shows", "minutes": 45}, {"key": "film", "label": "Films", "minutes": 110}, {"key": "game", "label": "Games", "minutes": 60}, {"key": "book", "label": "Books", "minutes": 30}, {"key": "podcast", "label": "Podcasts", "minutes": 50}], "picks": [{"minutes": 20, "rows": [{"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7", "why": "Pick up at Chapter 7 \u00b7 20 min of it"}, {"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": "", "why": "8 min"}]}, {"minutes": 30, "rows": [{"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7", "why": "Pick up at Chapter 7 \u00b7 30 min of it"}, {"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": "", "why": "8 min"}]}, {"minutes": 45, "rows": [{"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7", "why": "Pick up at Chapter 7 \u00b7 45 min of it"}, {"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": "", "why": "8 min"}]}, {"minutes": 60, "rows": [{"id": 1, "client_id": "s1", "kind": "show", "title": "Severance", "status": "playing", "minutes": 50, "sitting": 50, "episodes": 10, "season": 2, "episode": 3, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "S2 E3 of 10", "why": "Pick up at S2 E3 of 10 \u00b7 50 min"}, {"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7", "why": "Pick up at Chapter 7 \u00b7 60 min of it"}, {"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": "", "why": "8 min"}]}, {"minutes": 90, "rows": [{"id": 1, "client_id": "s1", "kind": "show", "title": "Severance", "status": "playing", "minutes": 50, "sitting": 50, "episodes": 10, "season": 2, "episode": 3, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "S2 E3 of 10", "why": "Pick up at S2 E3 of 10 \u00b7 50 min"}, {"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7", "why": "Pick up at Chapter 7 \u00b7 90 min of it"}, {"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": "", "why": "8 min"}]}, {"minutes": 120, "rows": [{"id": 1, "client_id": "s1", "kind": "show", "title": "Severance", "status": "playing", "minutes": 50, "sitting": 50, "episodes": 10, "season": 2, "episode": 3, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "S2 E3 of 10", "why": "Pick up at S2 E3 of 10 \u00b7 50 min"}, {"id": 2, "client_id": "", "kind": "book", "title": "Piranesi", "status": "playing", "minutes": null, "sitting": 30, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "7", "effort": "easy", "rating": null, "genres": [], "year": null, "linked": false, "started_on": "2026-12-07", "finished_on": null, "notes": "", "progress": "Chapter 7", "why": "Pick up at Chapter 7 \u00b7 120 min of it"}, {"id": 3, "client_id": "", "kind": "show", "title": "Bluey", "status": "want", "minutes": 8, "sitting": 8, "episodes": null, "season": null, "episode": null, "percent": null, "chapter": "", "effort": "easy", "rating": null, "genres": ["Drama"], "year": 2022, "linked": true, "started_on": null, "finished_on": null, "notes": "", "progress": "", "why": "8 min"}]}], "gentle": false, "releases": {"missing": ["RAWG"], "coming": [{"id": 2, "kind": "film", "title": "Big New Space Film", "shelf": "coming", "when": "26 Dec 2026", "reason": "New, and you like Science Fiction and Drama", "genres": []}, {"id": 1, "kind": "show", "title": "Severance: season 3", "shelf": "coming", "when": "16 Jan 2027", "reason": "A new season of Severance", "genres": []}], "like": [{"id": 3, "kind": "film", "title": "Contact", "shelf": "like", "when": "1997", "reason": "Because you liked Arrival", "genres": []}], "checked_at": "2026-12-07T08:00:00+00:00"}, "generated_at": "2026-12-07T08:00:00+00:00"}
    """#

    static func screen() throws -> RecScreen {
        try APIClient.decoder.decode(RecScreen.self, from: Data(screenJSON.utf8))
    }

    @Test func screenDecodes() throws {
        let screen = try Self.screen()
        #expect(screen.playing.map(\.title) == ["Severance", "Piranesi"])
        #expect(screen.playing[0].progress == "S2 E3 of 10" && screen.playing[0].linked && screen.playing[0].sitting == 50)
        #expect(screen.next.map(\.title) == ["Bluey", "Dune: Part Two"] && screen.next[1].effort == "focused")
        #expect(screen.history.first?.rating == 5 && screen.kinds.map(\.key) == ["show", "film", "game", "book", "podcast"])
        #expect(screen.picks(for: 30).map(\.title) == ["Piranesi", "Bluey"])
        #expect(screen.picks(for: 60).first?.why?.hasPrefix("Pick up at S2 E3") == true)
        #expect(!screen.gentle && screen.releases.missing == ["RAWG"])
        #expect(screen.releases.coming.map(\.title) == ["Big New Space Film", "Severance: season 3"])
        #expect(screen.releases.like.first?.reason == "Because you liked Arrival")
    }

    @Test func watchedItMovesOnAndRollsTheSeason() throws {
        let severance = try #require(try Self.screen().playing.first)
        #expect(severance.advanced().progress == "S2 E4 of 10")
        var last = severance
        last.episode = 10
        let next = last.advanced()
        #expect(next.season == 3 && next.episode == 1 && next.progress == "S3 E1 of 10")
        var podcast = RecItem.blank(kind: "podcast")
        podcast.title = "Hardcore History"
        let heard = podcast.advanced()
        #expect(heard.status == "playing" && heard.episode == 1 && heard.season == nil && heard.progress == "Episode 1")
    }

    @Test func wordsMatchTheShip() throws {
        let screen = try Self.screen()
        for row in screen.all { #expect(row.progressWords == row.progress) }
        #expect(screen.next[1].detail(kinds: screen.kinds) == "Film · 2016 · needs focus")
        #expect(screen.playing[1].detail(kinds: screen.kinds) == "Book · Chapter 7")
        #expect(RecRoomView.minutesWords(45) == "45 min" && RecRoomView.minutesWords(90) == "1 hr 30" && RecRoomView.minutesWords(120) == "2 hr")
        #expect(RecRoomView.keysHint(["RAWG"]).contains("games") && RecRoomView.keysHint(["TMDB", "RAWG"]).contains("TMDB and RAWG"))
    }

    @Test func aSavedRecordIsWhatTheShipReads() throws {
        var row = RecItem.blank(kind: "film", sitting: 110)
        row.title = "Arrival"
        row.minutes = 116
        let data = try #require(AppModel.encode(row))
        let body = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(body["client_id"] as? String == row.clientId && body["kind"] as? String == "film" && body["minutes"] as? Int == 116)
        #expect(body["status"] as? String == "want" && body["effort"] as? String == "easy")
    }
}
