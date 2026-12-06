import Foundation
import Testing
@testable import Starship

struct KitchenTests {
    static let screenJSON = """
    {"date":"2026-12-07","gauge":{"base_kj":9000,"worked_out_kj":10130,"override_kj":9000,"budget_from":"override","burnt_kj":1500,
     "max_kj":10500,"eaten_kj":1248,"logged_kj":1248,"health_kj":0,"eaten_from":"app","left_kj":9252,"words":"Room for a proper meal",
     "progress":0.119,"weight_kg":82.0,"weight_from":"typed"},
     "macros":[{"key":"protein","label":"Protein","eaten":10,"target":131,"unit":"g"},{"key":"carbs","label":"Carbs","eaten":46,"target":285,"unit":"g"},
               {"key":"fat","label":"Fat","eaten":6,"target":85,"unit":"g"}],
     "meals":[{"key":"breakfast","label":"Breakfast","kj":1248,"items":[{"id":1,"day":"2026-12-07","meal":"breakfast","name":"Rolled oats",
       "food_id":1,"recipe_id":null,"grams":80.0,"kj":1248,"protein_g":9.6,"carbs_g":46.4,"fat_g":6.4,"status":"logged","source":"phone"}]},
       {"key":"lunch","label":"Lunch","kj":0,"items":[]},{"key":"dinner","label":"Dinner","kj":0,"items":[]},{"key":"snack","label":"Snacks","kj":0,"items":[]}],
     "suggested_meal":"lunch",
     "recent":[{"id":1,"name":"Rolled oats","brand":"Uncle Tobys","code":"9300","kj_100g":1560.0,"protein_100g":12.0,"carbs_100g":58.0,
       "fat_100g":8.0,"serving_g":40.0,"serving_label":"1/2 cup","favourite":false,"source":"off","last_grams":80.0}],
     "favourites":[],"saved":[{"id":3,"name":"Oats breakfast","serves":1,"items":[],"method":"","kj_per_serve":1248,"protein_per_serve":9.6}],
     "profile":{"height_cm":180.0,"weight_kg":82.0,"birth_year":1988,"body":"male","activity":"light","override_kj":9000,"evening_check":false,
       "latest_weight_kg":82.0,"weight_from":"typed","worked_out_kj":10130,"set_up":true},
     "activities":[{"key":"sitting","label":"Mostly sitting"}],"generated_at":"2026-12-07T01:00:00+00:00"}
    """

    @Test func screenDecodes() throws {
        let screen = try APIClient.decoder.decode(KitchenScreen.self, from: Data(Self.screenJSON.utf8))
        #expect(screen.gauge.maxKj == 10500 && screen.gauge.leftKj == 9252)
        #expect(screen.recent.first?.kj100g == 1560 && screen.recent.first?.lastGrams == 80)
        #expect(screen.meals.first?.items.first?.proteinG == 9.6)
        #expect(screen.saved.first?.kjPerServe == 1248 && screen.profile.setUp)
    }

    @Test func loggingMovesTheGaugeAtOnce() throws {
        var screen = try APIClient.decoder.decode(KitchenScreen.self, from: Data(Self.screenJSON.utf8))
        let cake = MealEntry(id: -5, day: "2026-12-07", meal: "snack", name: "Cake", foodId: nil, recipeId: nil, grams: nil, kj: 8500,
                             proteinG: 5, carbsG: 100, fatG: 40, status: "logged", source: "quick")
        Kitchen.adding(cake, to: &screen)
        #expect(screen.gauge.eatenKj == 9748 && screen.gauge.leftKj == 752)
        #expect(screen.gauge.words == "Room for about a snack")
        #expect(screen.meals.first { $0.key == "snack" }?.kj == 8500)
        #expect(screen.macros.first { $0.key == "fat" }?.eaten == 46)
        Kitchen.removing(cake, from: &screen)
        #expect(screen.gauge.eatenKj == 1248 && screen.meals.first { $0.key == "snack" }?.items.isEmpty == true)
    }

    @Test func amountsAndMeals() throws {
        let screen = try APIClient.decoder.decode(KitchenScreen.self, from: Data(Self.screenJSON.utf8))
        let oats = screen.recent[0]
        #expect(Kitchen.startingGrams(oats) == 80)  // what he had last time
        #expect(Kitchen.scaled(oats, grams: 40).kj == 624)
        let calendar = Calendar.melbourne
        func at(_ hour: Int, _ minute: Int = 0) -> Date { calendar.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: hour, minute: minute))! }
        #expect(Kitchen.mealFor(at(7)) == "breakfast" && Kitchen.mealFor(at(12)) == "lunch")
        #expect(Kitchen.mealFor(at(16)) == "snack" && Kitchen.mealFor(at(19)) == "dinner" && Kitchen.mealFor(at(22)) == "snack")
        #expect(Kitchen.words(-2000).contains("fresh start"))
    }

    @Test func foodsAreSentWithTheShipsKeys() throws {
        let screen = try APIClient.decoder.decode(KitchenScreen.self, from: Data(Self.screenJSON.utf8))
        let data = AppModel.encode(AppModel.FoodBody(food: screen.recent[0]))!
        let json = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        #expect(json["kj_100g"] as? Double == 1560 && json["serving_g"] as? Double == 40 && json["serving_label"] as? String == "1/2 cup")
    }
}
