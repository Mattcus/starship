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

    @Test func sliceBDecodes() throws {
        let json = """
        {"date":"2026-12-07","calm":{"kind":"rest","until":"2026-12-07T11:00:00+00:00","label":"Evening off: crew quiet until 10 pm","can_end":false},
         "calm_options":[],"today":null,"suggest_low_energy":false,"recent":[],"week":null,"mood_words":{},"energy_words":{},
         "log":[{"id":3,"text":"Good mix.","day":"2026-12-07","created_at":"2026-12-07T09:00:00+00:00"}],
         "log_prompt":"What went well today?",
         "wins":[{"start":"2026-12-07","label":"This week","wins":[
            {"kind":"mission","title":"Finished Final mix","detail":"Bravado","day":"2026-12-07","symbol":"checkmark.seal.fill"},
            {"kind":"own","id":9,"title":"Ran 5k","detail":"","day":"2026-12-07","symbol":"star.fill"}]}],
         "load":{"days":[{"date":"2026-12-07","weekday":"Mon","day_type":"office","day_label":"Office day","level":"heavy","score":7.5,
            "summary":"1 event, 2 due","event_minutes":360,"events":[{"title":"Session","start_at":"2026-12-06T22:00:00+00:00"}],
            "missions":[{"id":4,"title":"Send stems","quest":"Bravado","fixed":false}],"invoices":[],"ghosts":[{"id":5,"title":"Content"}],
            "rest":[{"id":6,"title":"Evening off","status":"approved"}]}],
          "could_give":[{"kind":"move","task_id":4,"title":"Send stems","detail":"Bravado","from":"2026-12-07","to":"2026-12-09","label":"Move to Wed"},
                        {"kind":"skip","block_id":5,"title":"Content","detail":"Ghost block","from":"2026-12-07","label":"Skip it"}],
          "heavy_days":1},
         "rest_options":[{"key":"evening","label":"Evening off"}],"winddown":{"time":"21:30","routine":{"id":2,"title":"Wind-down"}}}
        """
        let screen = try APIClient.decoder.decode(ObservatoryScreen.self, from: Data(json.utf8))
        #expect(screen.calm?.canEnd == false)
        #expect(screen.log?.first?.text == "Good mix.")
        #expect(screen.wins?.first?.wins.last?.ownId == 9 && screen.wins?.first?.wins.first?.ownId == nil)
        #expect(screen.load?.couldGive.map(\.id) == ["move-4", "skip-5"])
        #expect(screen.load?.days.first?.rest.first?.status == "approved")
        #expect(screen.winddown?.routine?.title == "Wind-down")
    }

    @Test func clockAndDayHelpers() {
        #expect(Observatory.clockText(Observatory.clockDate("21:30")) == "21:30")
        #expect(Observatory.clockText(Observatory.clockDate("06:05")) == "06:05")
        #expect(Observatory.dayDate("2026-12-07").map { Calendar.melbourne.component(.weekday, from: $0) } == 2)  // a Monday
        #expect(Observatory.todayISO(Calendar.melbourne.date(from: DateComponents(year: 2026, month: 1, day: 5, hour: 23))!) == "2026-01-05")
    }
}
