import Foundation
import Testing
@testable import Starship

/// Phase 4 slice E: meal photos, the dinner plan and the grocery list on the phone.
struct KitchenPlanTests {
    static let extra = """
    ,"suggestions":[{"id":9,"day":"2026-12-07","meal":"dinner","name":"Chicken stir-fry","food_id":null,"recipe_id":null,"grams":450.0,
      "kj":2800,"protein_g":42.0,"carbs_g":70.0,"fat_g":18.0,"status":"suggested","source":"photo","photo":"api/v2/kitchen/photos/a.jpg",
      "ai_state":"ready","items":[{"name":"Rice","grams":200.0},{"name":"Chicken","grams":null}]}],
     "photo_reader":true,
     "plan":[{"day":"2026-12-07","label":"Today","dinner":{"id":1,"recipe_id":3,"name":"Oats breakfast","serves":2.0,"kj_per_serve":1248}},
             {"day":"2026-12-08","label":"Tomorrow","dinner":null}],
     "groceries":[{"id":4,"name":"Rice","amount":"450 g","ticked":false,"from_plan":true}]}
    """

    static func screen(withExtras: Bool = true) throws -> KitchenScreen {
        var json = KitchenTests.screenJSON.trimmingCharacters(in: .whitespacesAndNewlines)
        if withExtras { json = String(json.dropLast()) + extra }
        return try APIClient.decoder.decode(KitchenScreen.self, from: Data(json.utf8))
    }

    @Test func screenDecodesWithAndWithoutSliceE() throws {
        let old = try Self.screen(withExtras: false)  // a cache from slice D still opens
        #expect(old.suggestions == nil && old.plan == nil)
        let screen = try Self.screen()
        #expect(screen.suggestions?.first?.aiState == "ready" && screen.suggestions?.first?.items.count == 2)
        #expect(screen.plan?.first?.dinner?.recipeId == 3 && screen.groceries?.first?.fromPlan == true)
    }

    @Test func acceptingScalesThePortionOrUsesHisNumber() throws {
        let suggestion = try #require(try Self.screen().suggestions?.first)
        let more = Kitchen.accepted(suggestion, portion: 1.5, name: "", kj: nil)
        #expect(more.kj == 4200 && more.proteinG == 63 && more.grams == 675 && more.name == "Chicken stir-fry")
        let own = Kitchen.accepted(suggestion, portion: 1, name: "Stir-fry", kj: 1400)
        #expect(own.kj == 1400 && own.proteinG == 21 && own.name == "Stir-fry")
        #expect(Kitchen.portion(0.5) == "Half" && Kitchen.portion(1.25) == "1.25×")
    }

    @Test func acceptingMovesTheGaugeAndHidesThePhoto() throws {
        var screen = try Self.screen()
        let suggestion = try #require(screen.suggestions?.first)
        Kitchen.dropSuggestion(suggestion.id, from: &screen)
        Kitchen.adding(Kitchen.accepted(suggestion, portion: 1, name: "", kj: nil), to: &screen)
        #expect(screen.suggestions?.isEmpty == true && screen.gauge.eatenKj == 1248 + 2800)
        #expect(screen.meals.first { $0.key == "dinner" }?.items.first?.source == "photo")
    }

    @Test func planAndTicksShowAtOnce() throws {
        var screen = try Self.screen()
        let meal = try #require(screen.saved.first)
        Kitchen.plan(meal, serves: 3, on: "2026-12-08", in: &screen)
        #expect(screen.plan?[1].dinner?.name == "Oats breakfast" && screen.plan?[1].dinner?.serves == 3)
        Kitchen.plan(nil, serves: 1, on: "2026-12-07", in: &screen)
        #expect(screen.plan?[0].dinner == nil)
        Kitchen.tick(4, true, in: &screen)
        #expect(screen.groceries?.first?.ticked == true)
    }
}
