import Foundation
import Testing
@testable import Starship

struct HabitsTests {
    static let board = #"""
    {"date":"2026-12-13","slot":"morning",
     "habits":[{"id":1,"title":"Stretch","cadence":"daily","time_segment":"morning","room":"","active":true,"streak":3,"best_streak":5,
                "done_today":false,"due_today":true,"scheduled_today":true,"fits_now":true,"week":[true,false,true,true,true,false,false]}],
     "routines":[{"id":2,"title":"Morning","cadence":"daily","time_segment":"morning","room":"","active":true,
                  "steps":[{"title":"Water","minutes":1},{"title":"Stretch","minutes":10}],"minutes":11,"streak":0,"best_streak":0,
                  "done_today":false,"due_today":true,"scheduled_today":true,"fits_now":true}]}
    """#

    @Test func decodesAndTicksLocally() throws {
        var board = try APIClient.decoder.decode(HabitBoard.self, from: Data(Self.board.utf8))
        #expect(board.routines.first?.minutes == 11)
        board.setHabit(1) { $0.setToday(true) }
        let habit = try #require(board.habits.first)
        #expect(habit.doneToday && habit.streak == 4 && habit.week.last == true && !habit.dueToday)
        board.setHabit(1) { $0.setToday(false) }
        #expect(board.habits.first?.streak == 3)
    }

    @Test func addsEditsAndPutsAway() throws {
        var board = try APIClient.decoder.decode(HabitBoard.self, from: Data(Self.board.utf8))
        board.add(.routine, HabitEdit(title: "Wind-down", timeSegment: "wind_down", steps: [RoutineStep(title: "Read", minutes: 20)]))
        #expect(board.routines.last?.isLocal == true && board.routines.last?.minutes == 20)
        board.apply(HabitEdit(title: "Long stretch", cadence: "x_per_week:3"), toHabit: 1)
        #expect(board.habits.first?.title == "Long stretch")
        #expect(HabitWords.cadence("x_per_week:3") == "3× a week" && HabitWords.slot("wind_down") == "Wind-down")
        board.apply(HabitEdit(active: false), toHabit: 1)
        #expect(board.habits.isEmpty)
        let body = try #require(HabitBoard.cacheBody(board))
        #expect(try APIClient.decoder.decode(HabitBoard.self, from: body) == board)
    }

    @Test func searchAndRoutesDecode() throws {
        let json = #"{"query":"bravado","groups":[{"key":"project","title":"Projects","results":[{"kind":"project","id":1,"title":"Bravado Score","detail":"active","route":"project:1"}]},{"key":"contact","title":"Contacts","results":[{"kind":"contact","id":4,"title":"Sam","detail":"","route":null}]}]}"#
        let found = try APIClient.decoder.decode(SearchResponse.self, from: Data(json.utf8))
        #expect(found.groups.first?.results.first?.route == "project:1" && found.groups.last?.results.first?.route == nil)
        #expect(HabitRoute.routineId(from: HabitRoute.routine(7)) == 7 && HabitRoute.routineId(from: "habits") == nil)
        #expect(RoutinePlayerView.clock(65) == "1:05" && RoutinePlayerView.clock(-5) == "+0:05")
    }
}
