import PhotosUI
import SwiftUI

/// The Kitchen: today's kilojoule gauge (the budget plus what he burnt), the macro rings, and what he's eaten.
/// Plain rules, no AI. Opens from cache, and every log is queued so it works with no signal.
struct KitchenRoomView: View {
    @Environment(AppModel.self) var app
    @State var loader = ScreenLoader<KitchenScreen>(key: "kitchen", path: "api/v2/kitchen")
    @State private var logging: LogTarget?
    @State private var settingUp = false
    @State private var savingMeal: MealSlot?
    @State private var mealName = ""
    @State private var choosingPhoto = false
    @State private var takingPhoto = false
    @State private var picked: PhotosPickerItem?
    @State private var checking: MealSuggestion?

    struct LogTarget: Identifiable { let id = UUID(); let meal: String }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let screen = loader.value {
                    if !screen.profile.setUp { setupCard }
                    gaugeCard(screen)
                    HStack(spacing: Theme.Space.s) {
                        Button { logging = LogTarget(meal: Kitchen.mealFor(.now)) } label: {
                            Label("Log food", systemImage: "plus").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent).tint(Theme.Palette.kitchen).foregroundStyle(Theme.Palette.background)
                        Menu {
                            Button("Choose a photo", systemImage: "photo.on.rectangle") { choosingPhoto = true }
                            if CameraPicker.isAvailable {
                                Button("Take a photo", systemImage: "camera") { takingPhoto = true }
                            }
                        } label: {
                            Label("Photo", systemImage: "camera.fill").font(Theme.Font.bodyStrong)
                        }
                        .buttonStyle(.bordered).tint(Theme.Palette.kitchen)
                        .accessibilityLabel("Log a meal from a photo")
                    }
                    .controlSize(.large)
                    ForEach(screen.suggestions ?? []) { suggestion in
                        MealPhotoCard(suggestion: suggestion, photoReader: screen.photoReader ?? false,
                                      check: { checking = suggestion },
                                      logMyself: { logMyself(suggestion) },
                                      remove: { dropPhoto(suggestion) })
                    }
                    ForEach(screen.meals) { slot in mealCard(slot) }
                    planCard(screen)
                    if !screen.saved.isEmpty { savedCard(screen) }
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .refreshable { await loader.refresh(using: app) }
        .navigationTitle("Kitchen")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button("Energy budget", systemImage: "slider.horizontal.3") { settingUp = true }
            }
        }
        .sheet(item: $logging) { target in
            LogFoodSheet(meal: target.meal, recent: loader.value?.recent ?? [], favourites: loader.value?.favourites ?? [],
                         saved: loader.value?.saved ?? []) { entry, write in added(entry, then: write) }
        }
        .sheet(isPresented: $settingUp) {
            if let screen = loader.value {
                EnergySetupSheet(profile: screen.profile, activities: screen.activities, gauge: screen.gauge) { settle() }
            }
        }
        .alert("Save \(savingMeal?.label.lowercased() ?? "") as a meal", isPresented: Binding(get: { savingMeal != nil }, set: { if !$0 { savingMeal = nil } })) {
            TextField("Name", text: $mealName)
            Button("Save") {
                if let slot = savingMeal, !mealName.trimmingCharacters(in: .whitespaces).isEmpty {
                    let name = mealName
                    Task { await app.saveMeal(from: slot.key, name: name); await loader.refresh(using: app) }
                }
                mealName = ""
            }
            Button("Cancel", role: .cancel) { mealName = "" }
        } message: {
            Text("Log it again later in one tap.")
        }
        .photosPicker(isPresented: $choosingPhoto, selection: $picked, matching: .images)
        .onChange(of: picked) { _, item in
            guard let item else { return }
            picked = nil
            Task {
                if let data = try? await item.loadTransferable(type: Data.self), let small = WardrobePhotos.shrink(data) { sendPhoto(small) }
            }
        }
        .fullScreenCover(isPresented: $takingPhoto) {
            CameraPicker { data in
                if let data, let small = WardrobePhotos.shrink(data) { sendPhoto(small) }
            }
            .ignoresSafeArea()
        }
        .sheet(item: $checking) { suggestion in
            AcceptPhotoSheet(suggestion: suggestion) { portion, name, kj in accept(suggestion, portion: portion, name: name, kj: kj) }
        }
        .task { await loader.load(using: app) }
        .task(id: readingCount) { await watchReading() }
    }

    // MARK: Meal photos (slice E)

    private var readingCount: Int { loader.value?.suggestions?.filter { $0.aiState == "reading" }.count ?? 0 }

    /// While the Cook reads a photo, look again now and then (a minute at most), so the guess appears by itself.
    private func watchReading() async {
        guard readingCount > 0 else { return }
        for _ in 0..<12 {
            try? await Task.sleep(for: .seconds(5))
            guard !Task.isCancelled, readingCount > 0 else { return }
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }

    private func sendPhoto(_ photo: Data) {
        let clientId = UUID().uuidString
        let meal = Kitchen.mealFor(.now)
        loader.update { screen in
            let waiting = MealSuggestion(id: -Int.random(in: 1...1_000_000), day: Observatory.todayISO(.now), meal: meal, name: "Meal photo",
                                         grams: nil, kj: 0, proteinG: 0, carbsG: 0, fatG: 0, photo: nil, aiState: "reading", items: [],
                                         clientId: clientId)
            screen.suggestions = (screen.suggestions ?? []) + [waiting]
        }
        Task { await app.logMealPhoto(photo, meal: meal, clientId: clientId); settle() }
    }

    private func accept(_ suggestion: MealSuggestion, portion: Double, name: String, kj: Int?) {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        loader.update { screen in
            Kitchen.dropSuggestion(suggestion.id, from: &screen)
            Kitchen.adding(Kitchen.accepted(suggestion, portion: portion, name: name, kj: kj), to: &screen)
        }
        Task {
            await app.acceptMealPhoto(suggestion.id, portion: portion, name: name == suggestion.name ? nil : name, kj: kj.map(Double.init))
            settle()
        }
    }

    /// The Cook couldn't help (yet): hide the photo and log the meal by hand.
    private func logMyself(_ suggestion: MealSuggestion) {
        dropPhoto(suggestion)
        logging = LogTarget(meal: suggestion.meal)
    }

    private func dropPhoto(_ suggestion: MealSuggestion) {
        loader.update { Kitchen.dropSuggestion(suggestion.id, from: &$0) }
        guard suggestion.id > 0 else { return }
        Task { await app.removeMealEntry(suggestion.id); settle() }
    }

    // MARK: Dinners and groceries (slice E)

    private func planCard(_ screen: KitchenScreen) -> some View {
        let tonight = screen.plan?.first?.dinner
        let planned = screen.plan?.filter { $0.dinner != nil }.count ?? 0
        let toBuy = screen.groceries?.filter { !$0.ticked }.count ?? 0
        return NavigationLink {
            KitchenPlanView(loader: loader)
        } label: {
            Card {
                HStack {
                    SectionTitle(text: "Dinners and groceries")
                    Spacer()
                    Image(systemName: "chevron.right").foregroundStyle(Theme.Palette.textFaint)
                }
                if let tonight {
                    Label("Tonight: \(tonight.name)", systemImage: "fork.knife").font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                }
                Text(planned == 0 ? "Plan the week's dinners from your saved meals." :
                        "\(planned) dinner\(planned == 1 ? "" : "s") planned · \(toBuy) thing\(toBuy == 1 ? "" : "s") to buy")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
        .buttonStyle(.plain)
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }

    /// Show a log at once, then send it (queued) and settle with the ship's numbers.
    private func added(_ entry: MealEntry, then write: @escaping @MainActor () async -> Void) {
        loader.update { Kitchen.adding(entry, to: &$0) }
        Task { await write(); settle() }
    }

    // MARK: Setup

    private var setupCard: some View {
        Card(tint: Theme.Palette.kitchen.opacity(0.4)) {
            SectionTitle(text: "Energy budget")
            Text("Tell the Kitchen your height, weight, age and how active an ordinary day is, and it works out your daily kilojoules. Or type your own number.")
                .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            Button("Set up the budget") { settingUp = true }
                .buttonStyle(.bordered).tint(Theme.Palette.kitchen)
        }
    }

    // MARK: The gauge

    private func gaugeCard(_ screen: KitchenScreen) -> some View {
        let gauge = screen.gauge
        return Card {
            SectionTitle(text: "Today")
            HStack(alignment: .center, spacing: Theme.Space.l) {
                ZStack {
                    Circle().stroke(Theme.Palette.track, lineWidth: 16)
                    Circle().trim(from: 0, to: min(gauge.progress, 1))
                        .stroke(Theme.Palette.kitchen, style: StrokeStyle(lineWidth: 16, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                    if gauge.progress > 1 {  // over budget: a soft second lap, not a red warning
                        Circle().trim(from: 0, to: min(gauge.progress - 1, 0.5))
                            .stroke(Theme.Palette.kitchen.opacity(0.45), style: StrokeStyle(lineWidth: 8, lineCap: .round))
                            .rotationEffect(.degrees(-90)).padding(16)
                    }
                    VStack(spacing: 0) {
                        Text(abs(gauge.leftKj).formatted(.number.grouping(.automatic)))
                            .font(Theme.Font.title).foregroundStyle(Theme.Palette.textPrimary).monospacedDigit()
                        Text(gauge.leftKj >= 0 ? "kJ left" : "kJ over").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
                .frame(width: 150, height: 150)
                .animation(.easeOut(duration: 0.5), value: gauge.eatenKj)
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("\(Kitchen.kj(gauge.eatenKj)) eaten of \(Kitchen.kj(gauge.maxKj)). \(gauge.words)")
                VStack(alignment: .leading, spacing: Theme.Space.xs) {
                    Text(gauge.words).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    figure(gauge.budgetFrom == "default" ? "Starting budget" : "Budget", gauge.baseKj)
                    if gauge.burntKj > 0 { figure("Burnt", gauge.burntKj, symbol: "flame.fill") }
                    figure("Eaten", gauge.eatenKj, symbol: "fork.knife")
                }
            }
            if gauge.eatenFrom == "health" {
                Text("Eaten comes from Apple Health today (Lifesum or another app), because it's more than you've logged here.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            HStack(spacing: Theme.Space.m) {
                ForEach(screen.macros, id: \.key) { macro in macroRing(macro) }
            }
            .frame(maxWidth: .infinity)
            .padding(.top, Theme.Space.s)
        }
    }

    private func figure(_ label: String, _ value: Int, symbol: String = "target") -> some View {
        Label { Text("\(label) \(Kitchen.kj(value))").monospacedDigit() } icon: { Image(systemName: symbol) }
            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
    }

    private func macroRing(_ macro: MacroRing) -> some View {
        let colour = switch macro.key { case "protein": Theme.Palette.protein; case "carbs": Theme.Palette.carbs; default: Theme.Palette.fat }
        let share = macro.target > 0 ? min(Double(macro.eaten) / Double(macro.target), 1) : 0
        return VStack(spacing: Theme.Space.xs) {
            ZStack {
                Circle().stroke(Theme.Palette.track, lineWidth: 7)
                Circle().trim(from: 0, to: share).stroke(colour, style: StrokeStyle(lineWidth: 7, lineCap: .round)).rotationEffect(.degrees(-90))
                Text("\(macro.eaten)").font(Theme.Font.displayValue).foregroundStyle(Theme.Palette.textPrimary).monospacedDigit()
            }
            .frame(width: 58, height: 58)
            Text(macro.label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textPrimary)
            Text("of \(macro.target) \(macro.unit)").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .combine)
    }

    // MARK: Meals

    private func mealCard(_ slot: MealSlot) -> some View {
        Card {
            HStack {
                SectionTitle(text: slot.label)
                Spacer()
                if slot.kj > 0 { Text(Kitchen.kj(slot.kj)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).monospacedDigit() }
                Menu {
                    Button("Log \(slot.label.lowercased())", systemImage: "plus") { logging = LogTarget(meal: slot.key) }
                    if !slot.items.isEmpty {
                        Button("Save as a meal", systemImage: "square.and.arrow.down") { savingMeal = slot }
                    }
                } label: {
                    Image(systemName: "plus.circle.fill").font(.title3).foregroundStyle(Theme.Palette.kitchen)
                }
                .accessibilityLabel("Add to \(slot.label.lowercased())")
            }
            if slot.items.isEmpty {
                Text("Nothing yet.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            ForEach(slot.items) { entry in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(entry.name).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
                        if let grams = entry.grams {
                            Text(Kitchen.grams(grams)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                    }
                    Spacer()
                    Text(Kitchen.kj(entry.kj)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).monospacedDigit()
                }
                .contentShape(Rectangle())
                .contextMenu {
                    Button("Remove", systemImage: "trash", role: .destructive) { remove(entry) }
                }
            }
        }
    }

    private func remove(_ entry: MealEntry) {
        loader.update { Kitchen.removing(entry, from: &$0) }
        guard entry.id > 0 else { return }  // a just-queued one is refreshed away once it reaches the ship
        Task { await app.removeMealEntry(entry.id); settle() }
    }

    private func savedCard(_ screen: KitchenScreen) -> some View {
        Card {
            SectionTitle(text: "Saved meals")
            ForEach(screen.saved) { meal in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(meal.name).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                        Text("\(Kitchen.kj(meal.kjPerServe)) a serve").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    }
                    Spacer()
                    Button("Log") { logSaved(meal) }.buttonStyle(.bordered).tint(Theme.Palette.kitchen)
                }
                .contextMenu {
                    Button("Remove", systemImage: "trash", role: .destructive) {
                        Task { await app.removeSavedMeal(meal.id); settle() }
                    }
                }
            }
        }
    }

    private func logSaved(_ meal: SavedMeal) {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        let slot = Kitchen.mealFor(.now)
        added(MealEntry(id: -Int.random(in: 1...1_000_000), day: Observatory.todayISO(.now), meal: slot, name: meal.name, foodId: nil,
                        recipeId: meal.id, grams: nil, kj: meal.kjPerServe, proteinG: meal.proteinPerServe, carbsG: 0, fatG: 0,
                        status: "logged", source: "meal")) { await app.logSavedMeal(meal.id, meal: slot) }
    }
}
