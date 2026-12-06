import Foundation

/// The Kitchen (Phase 4, slice D), from /api/v2/kitchen.
nonisolated struct KitchenScreen: Codable, Sendable {
    var date: String
    var gauge: EnergyGauge
    var macros: [MacroRing]
    var meals: [MealSlot]
    var suggestedMeal: String
    var recent: [FoodRecord]
    var favourites: [FoodRecord]
    var saved: [SavedMeal]
    var profile: EnergyProfileRecord
    var activities: [KitchenChoice]
    // Slice E. Optional so a cache from before still opens.
    var suggestions: [MealSuggestion]?
    var photoReader: Bool?
    var plan: [PlanDay]?
    var groceries: [GroceryLine]?
}

/// A meal photo: "reading" or "waiting" until the Cook has a guess ("ready"), or "failed". Doesn't count until accepted.
nonisolated struct MealSuggestion: Codable, Hashable, Sendable, Identifiable {
    let id: Int
    let day: String
    let meal: String
    let name: String
    let grams: Double?
    let kj: Int
    let proteinG: Double
    let carbsG: Double
    let fatG: Double
    let photo: String?
    let aiState: String
    let items: [SuggestedItem]
    var clientId: String? = nil  // a just-taken photo, before the ship has it
}

nonisolated struct SuggestedItem: Codable, Hashable, Sendable {
    let name: String
    let grams: Double?
}

nonisolated struct PlanDay: Codable, Hashable, Sendable, Identifiable {
    let day: String
    let label: String
    var dinner: PlannedDinner?
    var id: String { day }
}

nonisolated struct PlannedDinner: Codable, Hashable, Sendable {
    let id: Int
    let recipeId: Int
    let name: String
    let serves: Double
    let kjPerServe: Int
}

nonisolated struct GroceryLine: Codable, Hashable, Sendable, Identifiable {
    let id: Int
    let name: String
    let amount: String
    var ticked: Bool
    let fromPlan: Bool
}

nonisolated struct EnergyGauge: Codable, Hashable, Sendable {
    var baseKj: Int
    var workedOutKj: Int?
    var overrideKj: Int?
    var budgetFrom: String  // worked_out, override or default
    var burntKj: Int
    var maxKj: Int
    var eatenKj: Int
    var loggedKj: Int
    var healthKj: Int
    var eatenFrom: String  // app, health or none
    var leftKj: Int
    var words: String
    var progress: Double
    var weightKg: Double?
    var weightFrom: String
}

nonisolated struct MacroRing: Codable, Hashable, Sendable {
    let key: String
    let label: String
    var eaten: Int
    let target: Int
    let unit: String
}

nonisolated struct MealSlot: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let label: String
    var kj: Int
    var items: [MealEntry]
    var id: String { key }
}

nonisolated struct MealEntry: Codable, Hashable, Sendable, Identifiable {
    let id: Int
    let day: String
    var meal: String
    let name: String
    let foodId: Int?
    let recipeId: Int?
    var grams: Double?
    var kj: Int
    var proteinG: Double
    var carbsG: Double
    var fatG: Double
    let status: String
    let source: String
}

/// A food: his own, one he used before, or an Open Food Facts result (no id until it's used). Values per 100 g.
nonisolated struct FoodRecord: Codable, Hashable, Sendable, Identifiable {
    let id: Int?
    let name: String
    let brand: String
    let code: String
    let kj100g: Double
    let protein100g: Double
    let carbs100g: Double
    let fat100g: Double
    let servingG: Double?
    let servingLabel: String
    var favourite: Bool
    let source: String
    let lastGrams: Double?

    /// The snake-case decoder reads "kj_100g" as "kj100G", so those four are spelled out.
    enum CodingKeys: String, CodingKey {
        case id, name, brand, code, servingG, servingLabel, favourite, source, lastGrams
        case kj100g = "kj100G", protein100g = "protein100G", carbs100g = "carbs100G", fat100g = "fat100G"
    }

    /// Stable for lists: the ship's id, else the barcode, else the name.
    var listID: String { id.map { "food-\($0)" } ?? (code.isEmpty ? "name-\(name)-\(brand)" : "code-\(code)") }
}

nonisolated struct SavedMeal: Codable, Hashable, Sendable, Identifiable {
    let id: Int
    let name: String
    let serves: Int
    let kjPerServe: Int
    let proteinPerServe: Double
}

nonisolated struct EnergyProfileRecord: Codable, Hashable, Sendable {
    var heightCm: Double?
    var weightKg: Double?
    var birthYear: Int?
    var body: String
    var activity: String
    var overrideKj: Int?
    var eveningCheck: Bool
    var latestWeightKg: Double?
    var weightFrom: String
    var workedOutKj: Int?
    var setUp: Bool
}

nonisolated struct KitchenChoice: Codable, Hashable, Sendable {
    let key: String
    let label: String
}

nonisolated struct FoodSearchResult: Codable, Sendable {
    let foods: [FoodRecord]
    let reached: Bool
}

/// The Kitchen's plain rules on the phone, matching the ship's (`backend/app/kitchen.py`), so a log shows at once.
enum Kitchen {
    static let meals = [("breakfast", "Breakfast"), ("lunch", "Lunch"), ("dinner", "Dinner"), ("snack", "Snacks")]

    struct Totals: Equatable { var kj: Double; var protein: Double; var carbs: Double; var fat: Double }

    static func scaled(_ food: FoodRecord, grams: Double) -> Totals {
        let share = grams / 100
        return Totals(kj: food.kj100g * share, protein: food.protein100g * share, carbs: food.carbs100g * share, fat: food.fat100g * share)
    }

    /// The amount to start with: what he had last time, else one serve, else 100 g.
    static func startingGrams(_ food: FoodRecord) -> Double { food.lastGrams ?? food.servingG ?? 100 }

    static func mealFor(_ date: Date, calendar: Calendar = .melbourne) -> String {
        let parts = calendar.dateComponents([.hour, .minute], from: date)
        let minutes = (parts.hour ?? 0) * 60 + (parts.minute ?? 0)
        if minutes < 10 * 60 + 30 { return "breakfast" }
        if minutes < 15 * 60 { return "lunch" }
        if minutes >= 17 * 60 && minutes < 21 * 60 + 30 { return "dinner" }
        return "snack"
    }

    static func words(_ left: Int) -> String {
        if left >= 2500 { return "Room for a proper meal" }
        if left >= 1000 { return "Room for a decent snack" }
        if left >= 300 { return "Room for about a snack" }
        if left > -300 { return "Right about on budget" }
        return "A bit over today. Tomorrow's a fresh start."
    }

    static func kj(_ value: Int) -> String { "\(value.formatted(.number.grouping(.automatic))) kJ" }

    static func grams(_ value: Double) -> String {
        value.rounded() == value ? "\(Int(value)) g" : String(format: "%.1f g", value)
    }

    /// Add a just-logged entry to the cached screen, so the gauge moves before the ship answers.
    static func adding(_ entry: MealEntry, to screen: inout KitchenScreen) {
        if let index = screen.meals.firstIndex(where: { $0.key == entry.meal }) {
            screen.meals[index].items.append(entry)
            screen.meals[index].kj += entry.kj
        }
        screen.gauge.loggedKj += entry.kj
        screen.gauge.eatenKj = max(screen.gauge.loggedKj, screen.gauge.healthKj)
        recount(&screen, protein: entry.proteinG, carbs: entry.carbsG, fat: entry.fatG)
    }

    static func removing(_ entry: MealEntry, from screen: inout KitchenScreen) {
        for index in screen.meals.indices {
            if let at = screen.meals[index].items.firstIndex(where: { $0.id == entry.id }) {
                screen.meals[index].items.remove(at: at)
                screen.meals[index].kj -= entry.kj
            }
        }
        screen.gauge.loggedKj -= entry.kj
        screen.gauge.eatenKj = max(screen.gauge.loggedKj, screen.gauge.healthKj)
        recount(&screen, protein: -entry.proteinG, carbs: -entry.carbsG, fat: -entry.fatG)
    }

    // MARK: Slice E

    /// The portion slider's stops: a quarter of what the Cook saw up to three times as much.
    static let portionRange = 0.25...3.0

    static func portion(_ value: Double) -> String {
        switch value {
        case 0.25: "A quarter"
        case 0.5: "Half"
        case 0.75: "Three quarters"
        case 1: "As the Cook saw it"
        case 1.5: "One and a half"
        case 2: "Double"
        default: "\(value.formatted(.number.precision(.fractionLength(0...2))))×"
        }
    }

    /// The Cook's guess, scaled by his portion, as it will count once accepted.
    static func accepted(_ suggestion: MealSuggestion, portion: Double, name: String, kj: Int?) -> MealEntry {
        let share = kj.map { suggestion.kj > 0 ? Double($0) / Double(suggestion.kj) : 1 } ?? portion
        return MealEntry(id: suggestion.id, day: suggestion.day, meal: suggestion.meal, name: name.isEmpty ? suggestion.name : name,
                         foodId: nil, recipeId: nil, grams: suggestion.grams.map { ($0 * share).rounded() },
                         kj: kj ?? Int((Double(suggestion.kj) * share).rounded()), proteinG: suggestion.proteinG * share,
                         carbsG: suggestion.carbsG * share, fatG: suggestion.fatG * share, status: "logged", source: "photo")
    }

    static func dropSuggestion(_ id: Int, from screen: inout KitchenScreen) {
        screen.suggestions?.removeAll { $0.id == id }
    }

    static func tick(_ id: Int, _ on: Bool, in screen: inout KitchenScreen) {
        guard let index = screen.groceries?.firstIndex(where: { $0.id == id }) else { return }
        screen.groceries?[index].ticked = on
    }

    static func plan(_ meal: SavedMeal?, serves: Double, on day: String, in screen: inout KitchenScreen) {
        guard var days = screen.plan, let index = days.firstIndex(where: { $0.day == day }) else { return }
        let id = days[index].dinner?.id ?? -1
        days[index].dinner = meal.map { PlannedDinner(id: id, recipeId: $0.id, name: $0.name, serves: serves, kjPerServe: $0.kjPerServe) }
        screen.plan = days
    }

    private static func recount(_ screen: inout KitchenScreen, protein: Double, carbs: Double, fat: Double) {
        screen.gauge.leftKj = screen.gauge.maxKj - screen.gauge.eatenKj
        screen.gauge.words = words(screen.gauge.leftKj)
        screen.gauge.progress = screen.gauge.maxKj > 0 ? min(Double(screen.gauge.eatenKj) / Double(screen.gauge.maxKj), 1.5) : 0
        for index in screen.macros.indices {
            let change = switch screen.macros[index].key { case "protein": protein; case "carbs": carbs; default: fat }
            screen.macros[index].eaten = max(0, screen.macros[index].eaten + Int(change.rounded()))
        }
    }
}
