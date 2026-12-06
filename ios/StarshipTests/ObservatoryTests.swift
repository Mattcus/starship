import Foundation
import Testing
@testable import Starship

struct ObservatoryTests {
    @Test func breathingFollowsThePattern() {
        let box = BreathPattern.all.first { $0.id == "box" }!
        #expect(box.cycle == 16)
        #expect(box.state(at: 0).word == "Breathe in")
        #expect(abs(box.state(at: 4).size - 1) < 0.001)       // full at the top of the breath
        #expect(box.state(at: 5).word == "Hold")
        #expect(box.state(at: 9).word == "Breathe out")
        #expect(abs(box.state(at: 12.01).size) < 0.01)         // empty after breathing out
        #expect(box.state(at: 17).word == "Breathe in")         // and round again
        #expect(box.state(at: 2).size > 0.4 && box.state(at: 2).size < 0.6)
    }

    @Test func calmLengthsMatchTheShip() {
        let calendar = Calendar.melbourne
        let afternoon = calendar.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 14))!
        #expect(Observatory.calmEnd("hour", from: afternoon) == afternoon.addingTimeInterval(3600))
        #expect(Observatory.calmEnd("tonight", from: afternoon) == calendar.date(from: DateComponents(year: 2026, month: 12, day: 8, hour: 7)))
        #expect(Observatory.calmEnd("day", from: afternoon) == calendar.date(from: DateComponents(year: 2026, month: 12, day: 8)))
        let early = calendar.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 2))!
        #expect(Observatory.calmEnd("tonight", from: early) == calendar.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 7)))
    }

    @Test func screenDecodes() throws {
        let json = """
        {"date":"2026-12-07","calm":{"kind":"hour","until":"2026-12-07T04:00:00+00:00","label":"Crew quiet until 3 pm"},
         "calm_options":[{"key":"hour","label":"For an hour"}],
         "today":{"id":1,"mood":4,"energy":2,"note":"","mood_word":"Good","energy_word":"Low","created_at":"2026-12-07T01:00:00.123456+00:00"},
         "suggest_low_energy":true,"recent":[],"week":{"mood":4.0,"energy":2.0,"count":1},
         "mood_words":{"1":"Rough"},"energy_words":{"1":"Empty"},"generated_at":"2026-12-07T01:00:00+00:00"}
        """
        let screen = try APIClient.decoder.decode(ObservatoryScreen.self, from: Data(json.utf8))
        #expect(screen.calm?.label == "Crew quiet until 3 pm")
        #expect(screen.today?.energyWord == "Low" && screen.suggestLowEnergy)
        #expect(ISO8601DateFormatter.flexible(screen.today!.createdAt!) != nil)
    }
}
