import SwiftUI

typealias KitchenLogged = (MealEntry, @escaping @MainActor () async -> Void) -> Void

/// Log food without AI: search (his own foods and Open Food Facts), recent and favourite foods, saved meals, or a quick add.
/// Recent, favourites and saved meals come from the cached screen, so they work with no signal.
struct LogFoodSheet: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State var meal: String
    let recent: [FoodRecord]
    let favourites: [FoodRecord]
    let saved: [SavedMeal]
    let onLogged: KitchenLogged
    @State private var query = ""
    @State private var results: [FoodRecord] = []
    @State private var searching = false
    @State private var unreachable = false
    @State private var searched = ""  // the query the results belong to, so "Nothing found" never flashes early
    @State private var quickAdding = false

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Picker("Meal", selection: $meal) {
                        ForEach(Kitchen.meals, id: \.0) { key, label in Text(label).tag(key) }
                    }
                    .pickerStyle(.segmented)
                    .listRowBackground(Color.clear)
                }
                if query.trimmingCharacters(in: .whitespaces).isEmpty {
                    Section { Button("Quick add kilojoules", systemImage: "bolt.fill") { quickAdding = true } }
                    if !favourites.isEmpty { Section("Favourites") { ForEach(favourites, id: \.listID) { row($0) } } }
                    if !saved.isEmpty {
                        Section("Saved meals") {
                            ForEach(saved) { savedMeal in
                                Button { logSaved(savedMeal) } label: {
                                    LabeledContent(savedMeal.name, value: Kitchen.kj(savedMeal.kjPerServe))
                                }
                                .tint(Theme.Palette.textPrimary)
                            }
                        }
                    }
                    if !recent.isEmpty { Section("Recent") { ForEach(recent, id: \.listID) { row($0) } } }
                } else {
                    let local = (favourites + recent).filter { $0.name.localizedCaseInsensitiveContains(query) }
                    let found = results.filter { result in !local.contains { $0.listID == result.listID } }
                    if !local.isEmpty { Section("Yours") { ForEach(local, id: \.listID) { row($0) } } }
                    Section {
                        if searching { ProgressView().frame(maxWidth: .infinity) }
                        ForEach(found, id: \.listID) { row($0) }
                        if !searching && searched == query.trimmingCharacters(in: .whitespaces) && found.isEmpty && local.isEmpty {
                            Text(unreachable ? "Food search can't be reached right now. Quick add still works." : "Nothing found.")
                                .foregroundStyle(Theme.Palette.textSecondary)
                        }
                        Button("Quick add \"\(query)\"", systemImage: "bolt.fill") { quickAdding = true }
                    } header: {
                        Text("Open Food Facts")
                    } footer: {
                        Text("Australian products first. Values are per 100 g as printed on the label.")
                    }
                }
            }
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Search foods")
            .navigationTitle("Log food")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Close") { dismiss() } } }
            .navigationDestination(for: FoodRecord.self) { food in
                FoodAmountView(food: food, meal: meal) { entry, write in onLogged(entry, write); dismiss() }
            }
            .sheet(isPresented: $quickAdding) {
                QuickAddView(name: query, meal: meal) { entry, write in onLogged(entry, write); dismiss() }
            }
            .task(id: query) { await search() }
        }
    }

    private func row(_ food: FoodRecord) -> some View {
        NavigationLink(value: food) {
            VStack(alignment: .leading, spacing: 2) {
                HStack {
                    Text(food.name).foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
                    if food.favourite { Image(systemName: "star.fill").font(.caption).foregroundStyle(Theme.Palette.accent) }
                }
                Text([food.brand, "\(Int(food.kj100g.rounded())) kJ / 100 g"].filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    private func search() async {
        let text = query.trimmingCharacters(in: .whitespaces)
        guard text.count >= 2 else { results = []; return }
        try? await Task.sleep(for: .milliseconds(350))  // wait for typing to pause
        guard !Task.isCancelled else { return }
        searching = true
        defer { searching = false }
        do {
            let found = try await app.searchFoods(text)
            guard !Task.isCancelled else { return }
            results = found.foods
            unreachable = !found.reached
            searched = text
        } catch {
            guard !Task.isCancelled else { return }
            results = []
            unreachable = true
            searched = text
        }
    }

    private func logSaved(_ savedMeal: SavedMeal) {
        let slot = meal
        onLogged(MealEntry(id: -Int.random(in: 1...1_000_000), day: Observatory.todayISO(.now), meal: slot, name: savedMeal.name,
                           foodId: nil, recipeId: savedMeal.id, grams: nil, kj: savedMeal.kjPerServe, proteinG: savedMeal.proteinPerServe,
                           carbsG: 0, fatG: 0, status: "logged", source: "meal")) { await app.logSavedMeal(savedMeal.id, meal: slot) }
        dismiss()
    }
}

/// How much: serves when the label gives a serving size, otherwise grams. Shows the kilojoules and macros as it changes.
struct FoodAmountView: View {
    @Environment(AppModel.self) private var app
    let food: FoodRecord
    @State var meal: String
    let onLogged: KitchenLogged
    @State private var grams: Double = 100
    @State private var favourite = false

    init(food: FoodRecord, meal: String, onLogged: @escaping KitchenLogged) {
        self.food = food
        self._meal = State(initialValue: meal)
        self.onLogged = onLogged
        self._grams = State(initialValue: Kitchen.startingGrams(food))
        self._favourite = State(initialValue: food.favourite)
    }

    var body: some View {
        let totals = Kitchen.scaled(food, grams: grams)
        Form {
            Section {
                VStack(alignment: .leading, spacing: 2) {
                    Text(food.name).font(Theme.Font.heading)
                    if !food.brand.isEmpty { Text(food.brand).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                }
            }
            Section("Amount") {
                if let serving = food.servingG {
                    Stepper(value: Binding(get: { grams / serving }, set: { grams = ($0 * serving).rounded() }), in: 0.5...20, step: 0.5) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(servesText(grams / serving))
                            Text("A serve is \(food.servingLabel.isEmpty ? Kitchen.grams(serving) : food.servingLabel)")
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                    }
                }
                HStack {
                    Text("Grams")
                    Spacer()
                    TextField("Grams", value: $grams, format: .number.precision(.fractionLength(0...1)))
                        .keyboardType(.decimalPad).multilineTextAlignment(.trailing).frame(width: 100)
                }
                Picker("Meal", selection: $meal) {
                    ForEach(Kitchen.meals, id: \.0) { key, label in Text(label).tag(key) }
                }
            }
            Section {
                LabeledContent("Energy", value: Kitchen.kj(Int(totals.kj.rounded())))
                LabeledContent("Protein", value: Kitchen.grams((totals.protein * 10).rounded() / 10))
                LabeledContent("Carbs", value: Kitchen.grams((totals.carbs * 10).rounded() / 10))
                LabeledContent("Fat", value: Kitchen.grams((totals.fat * 10).rounded() / 10))
            }
            if let id = food.id {
                Section {
                    Toggle("Favourite", isOn: $favourite)
                        .onChange(of: favourite) { _, on in Task { await app.setFavourite(id, on) } }
                }
            }
            Section {
                Button { log() } label: { Text("Log \(Kitchen.kj(Int(totals.kj.rounded())))").frame(maxWidth: .infinity).font(Theme.Font.bodyStrong) }
                    .disabled(grams <= 0 || grams > 5000)
            }
        }
        .navigationTitle("How much?")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func servesText(_ serves: Double) -> String {
        let count = serves.rounded() == serves ? "\(Int(serves))" : String(format: "%.1f", serves)
        return "\(count) \(serves == 1 ? "serve" : "serves")"
    }

    private func log() {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        let totals = Kitchen.scaled(food, grams: grams)
        let amount = grams
        let slot = meal
        let food = food
        onLogged(MealEntry(id: -Int.random(in: 1...1_000_000), day: Observatory.todayISO(.now), meal: slot, name: food.name,
                           foodId: food.id, recipeId: nil, grams: amount, kj: Int(totals.kj.rounded()), proteinG: totals.protein,
                           carbsG: totals.carbs, fatG: totals.fat, status: "logged", source: "phone")) {
            await app.logFood(food, grams: amount, meal: slot)
        }
    }
}

/// Just the kilojoules (and macros if he knows them), for when there's no label to search.
struct QuickAddView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State var name: String
    @State var meal: String
    let onLogged: KitchenLogged
    @State private var kj: Double?
    @State private var protein: Double?
    @State private var carbs: Double?
    @State private var fat: Double?

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("What was it? (optional)", text: $name)
                    HStack {
                        Text("Kilojoules")
                        Spacer()
                        TextField("kJ", value: $kj, format: .number).keyboardType(.numberPad).multilineTextAlignment(.trailing).frame(width: 110)
                    }
                    Picker("Meal", selection: $meal) {
                        ForEach(Kitchen.meals, id: \.0) { key, label in Text(label).tag(key) }
                    }
                }
                Section("If you know them") {
                    gramsField("Protein", $protein)
                    gramsField("Carbs", $carbs)
                    gramsField("Fat", $fat)
                }
            }
            .navigationTitle("Quick add")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Log") { log() }.disabled((kj ?? 0) <= 0) }
            }
        }
        .presentationDetents([.medium, .large])
    }

    private func gramsField(_ label: String, _ value: Binding<Double?>) -> some View {
        HStack {
            Text(label)
            Spacer()
            TextField("g", value: value, format: .number).keyboardType(.decimalPad).multilineTextAlignment(.trailing).frame(width: 90)
        }
    }

    private func log() {
        guard let kj, kj > 0 else { return }
        let title = name.trimmingCharacters(in: .whitespaces).isEmpty ? "Quick add" : name.trimmingCharacters(in: .whitespaces)
        let (slot, protein, carbs, fat) = (meal, protein, carbs, fat)
        onLogged(MealEntry(id: -Int.random(in: 1...1_000_000), day: Observatory.todayISO(.now), meal: slot, name: title, foodId: nil,
                           recipeId: nil, grams: nil, kj: Int(kj.rounded()), proteinG: protein ?? 0, carbsG: carbs ?? 0, fatG: fat ?? 0,
                           status: "logged", source: "quick")) {
            await app.quickAdd(name: title, kj: kj, protein: protein, carbs: carbs, fat: fat, meal: slot)
        }
        dismiss()
    }
}

/// The energy budget: worked out from height, weight, age, body and an ordinary day, or his own number.
struct EnergySetupSheet: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    let activities: [KitchenChoice]
    let gauge: EnergyGauge
    let onSaved: () -> Void
    @State private var height: Double?
    @State private var weight: Double?
    @State private var birthYear: Int?
    @State private var bodyKind: String
    @State private var activity: String
    @State private var useOwn: Bool
    @State private var own: Int?
    @State private var eveningCheck: Bool
    private let healthWeight: Double?

    init(profile: EnergyProfileRecord, activities: [KitchenChoice], gauge: EnergyGauge, onSaved: @escaping () -> Void) {
        self.activities = activities
        self.gauge = gauge
        self.onSaved = onSaved
        _height = State(initialValue: profile.heightCm)
        _weight = State(initialValue: profile.weightKg)
        _birthYear = State(initialValue: profile.birthYear)
        _bodyKind = State(initialValue: profile.body)
        _activity = State(initialValue: profile.activity)
        _useOwn = State(initialValue: profile.overrideKj != nil)
        _own = State(initialValue: profile.overrideKj)
        _eveningCheck = State(initialValue: profile.eveningCheck)
        healthWeight = profile.weightFrom == "health" ? profile.latestWeightKg : nil
    }

    /// The same Mifflin-St Jeor sum as the ship, so the number updates as he types.
    private var workedOut: Int? {
        guard let height, let kilos = healthWeight ?? weight, let birthYear, ["male", "female"].contains(bodyKind) else { return nil }
        let age = Double(Calendar.melbourne.component(.year, from: .now) - birthYear)
        let kcal = 10 * kilos + 6.25 * height - 5 * age + (bodyKind == "male" ? 5 : -161)
        let factor = ["sitting": 1.2, "light": 1.375, "on_feet": 1.55, "physical": 1.725][activity] ?? 1.375
        return Int((kcal * factor * 4.184 / 10).rounded()) * 10
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    number("Height", value: $height, unit: "cm")
                    if let healthWeight {
                        LabeledContent("Weight", value: String(format: "%.1f kg (Apple Health)", healthWeight))
                    } else {
                        number("Weight", value: $weight, unit: "kg")
                    }
                    HStack {
                        Text("Year born")
                        Spacer()
                        TextField("", value: $birthYear, format: .number.grouping(.never), prompt: Text("–")).keyboardType(.numberPad)
                            .multilineTextAlignment(.trailing).frame(width: 90)
                    }
                    Picker("Body", selection: $bodyKind) {
                        Text("Choose").tag("")
                        Text("Male").tag("male")
                        Text("Female").tag("female")
                    }
                    Picker("An ordinary day", selection: $activity) {
                        ForEach(activities, id: \.key) { Text($0.label).tag($0.key) }
                    }
                } header: {
                    Text("About you")
                } footer: {
                    Text(workedOut.map { "Works out at \(Kitchen.kj($0)) a day, before workouts. Workouts from Apple Health are added on top each day." }
                         ?? "Fill these in and the Kitchen works out your daily kilojoules (the Mifflin-St Jeor formula).")
                }
                Section {
                    Toggle("Use my own number", isOn: $useOwn)
                    if useOwn {
                        HStack {
                            Text("Daily budget")
                            Spacer()
                            TextField("kJ", value: $own, format: .number).keyboardType(.numberPad).multilineTextAlignment(.trailing).frame(width: 110)
                            Text("kJ").foregroundStyle(Theme.Palette.textSecondary)
                        }
                    }
                } footer: {
                    Text("For example the number Lifesum gives you. It replaces the worked-out one; workouts are still added on top.")
                }
                Section {
                    Toggle("Evening check from the Cook", isOn: $eveningCheck)
                } footer: {
                    Text("One gentle \"log dinner?\" between 7:30 and 9 pm if dinner isn't logged. Off by default, and quiet in calm mode.")
                }
            }
            .navigationTitle("Energy budget")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Save") { save() }.disabled(useOwn && !(3000...25000).contains(own ?? 0)) }
            }
        }
    }

    private func number(_ label: String, value: Binding<Double?>, unit: String) -> some View {
        HStack {
            Text(label)
            Spacer()
            TextField("", value: value, format: .number.precision(.fractionLength(0...1)), prompt: Text("–")).keyboardType(.decimalPad)
                .multilineTextAlignment(.trailing).frame(width: 80)
            Text(unit).foregroundStyle(Theme.Palette.textSecondary)
        }
    }

    private func save() {
        let profile = AppModel.EnergyProfileBody(heightCm: height, weightKg: weight, birthYear: birthYear, body: bodyKind, activity: activity,
                                                 overrideKj: useOwn ? own : nil, eveningCheck: eveningCheck)
        Task { await app.setEnergyProfile(profile); onSaved() }
        dismiss()
    }
}
