import SwiftUI

/// The Gym: today's workout, picked and sized by plain rules (sleep, energy, the week so far, free time and the weather).
/// Opens from cache. A workout runs on the phone and is sent once, at the end, so it works with no signal.
struct GymRoomView: View {
    @Environment(AppModel.self) var app
    @State var loader = ScreenLoader<GymScreen>(key: "gym", path: "api/v2/gym")
    private var store = WorkoutStore.shared
    private var active: ActiveWorkout? { store.active }
    @State private var showingWorkout = false
    @State private var place = "gym"
    @State private var days = 3
    @State private var measuring = false
    @State private var settingBody = false
    @State private var editingPlan = false
    @State private var showingPlaces = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let active { inProgressCard(active) }
                if let screen = loader.value {
                    if screen.plan == nil {
                        setupCard(screen)
                    } else {
                        if let next = screen.next, active == nil { nextCard(next) }
                        weekCard(screen.week)
                        if let plan = screen.plan { planCard(plan) }
                    }
                    if let build = screen.build {
                        BuildCard(build: build, addMeasure: { measuring = true }, setBody: { settingBody = true },
                                  remove: removeMeasure, addGoal: addGoal)
                    }
                    if !screen.recent.isEmpty { recentCard(screen.recent) }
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
        .navigationTitle("Gym")
        .toolbarTitleDisplayMode(.large)
        .fullScreenCover(isPresented: $showingWorkout) {
            if let current = active {
                ActiveWorkoutView(workout: current,
                                  change: { store.set($0) },
                                  finish: finish,
                                  cancel: { store.set(nil); showingWorkout = false })
            }
        }
        .sheet(isPresented: $measuring) {
            if let build = loader.value?.build {
                MeasureSheet(kinds: build.kinds, last: Dictionary(uniqueKeysWithValues: build.measures.map { ($0.kind, $0.value) }),
                             save: addMeasure)
            }
        }
        .sheet(isPresented: $editingPlan) {
            if let screen = loader.value, let plan = screen.plan {
                PlanEditorView(draft: PlanDraft(plan), places: screen.locations ?? [], library: screen.library ?? [],
                               labels: screen.equipment ?? [], save: savePlan)
            }
        }
        .sheet(isPresented: $showingPlaces) {
            if let screen = loader.value {
                PlacesView(places: screen.locations ?? [], labels: screen.equipment ?? [], save: savePlace, remove: removePlace)
            }
        }
        .sheet(isPresented: $settingBody) {
            if let build = loader.value?.build {
                BodySheet(estimate: build.estimate) { cm, body in
                    Task { await app.setBody(heightCm: cm, body: body); settle() }
                }
            }
        }
        .task { await loader.load(using: app) }
        .onChange(of: loader.value?.next, initial: true) { _, next in
            // The Watch can start the next workout from the wrist.
            let ready = next.flatMap { $0.fit.status == "done" ? nil : ActiveWorkout(from: $0) }
            store.offer(ready)
        }
        .onChange(of: store.active?.clientId) { _, now in
            if now == nil { showingWorkout = false; settle() }  // finished or stopped on the Watch
        }
    }

    // MARK: Build tracker (slice G)

    private func addMeasure(_ kind: MeasureKind, _ value: Double) {
        let today = Observatory.todayISO(.now)
        loader.update { screen in
            if var build = screen.build { Build.adding(kind: kind, value: value, day: today, to: &build); screen.build = build }
        }
        Task { await app.addMeasure(kind: kind.key, value: value, day: today); settle() }
    }

    private func removeMeasure(_ measure: BuildMeasure) {
        guard let id = measure.lastId else { return }
        Task { await app.removeMeasure(id); settle() }
    }

    private func addGoal() {
        loader.update { $0.build?.goalOnBridge = true }
        Task { await app.addHealthGoal(); settle() }
    }

    // MARK: Cards

    private func setupCard(_ screen: GymScreen) -> some View {
        Card {
            SectionTitle(text: "Training plan")
            Text("No plan yet. Tap the coach in the corner to write one with them, or start with a simple plan now.")
                .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            if let locations = screen.locations, !locations.isEmpty {
                Picker("Where", selection: $place) {
                    ForEach(locations) { Text($0.name).tag($0.key) }
                }
                .pickerStyle(.segmented)
            } else {
                Picker("Where", selection: $place) {
                    ForEach(screen.places, id: \.key) { Text($0.label).tag($0.key) }
                }
                .pickerStyle(.segmented)
            }
            Stepper("\(days) day\(days == 1 ? "" : "s") a week", value: $days, in: 1...6).font(Theme.Font.bodyStrong)
            Button {
                Task { await app.pickStarterPlan(place: place, days: days); await loader.refresh(using: app) }
            } label: {
                Text("Start this plan").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(Theme.Palette.gym).foregroundStyle(Theme.Palette.background).controlSize(.large)
            if screen.locations != nil {
                Button("Places and equipment", systemImage: "dumbbell") { showingPlaces = true }
                    .font(Theme.Font.caption).tint(Theme.Palette.gym)
            }
        }
    }

    private func inProgressCard(_ workout: ActiveWorkout) -> some View {
        Card(tint: Theme.Palette.gym.opacity(0.4)) {
            SectionTitle(text: "In progress")
            Text(workout.name).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
            if workout.kind == "run" {
                Text("Started \(workout.startedAt.formatted(date: .omitted, time: .shortened))")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            } else {
                Text("\(workout.setsDone) of \(workout.setsTotal) sets done").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            Button { showingWorkout = true } label: {
                Text("Carry on").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(Theme.Palette.gym).foregroundStyle(Theme.Palette.background).controlSize(.large)
        }
    }

    private func nextCard(_ next: NextWorkout) -> some View {
        let fit = next.fit
        let ready = fit.status == "go" || fit.status == "shorten"
        return Card {
            SectionTitle(text: ready ? "Today" : "Next up")
            HStack(spacing: Theme.Space.s) {
                Image(systemName: Gym.statusSymbol(fit.status)).font(.title2).foregroundStyle(Theme.Palette.gym)
                VStack(alignment: .leading, spacing: 2) {
                    Text(next.name).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                    Text(fit.words).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            HStack(spacing: Theme.Space.m) {
                Label("\(fit.minutes) min", systemImage: "clock")
                if let slot = fit.slot { Label("\(Gym.time(slot.start))–\(Gym.time(slot.end))", systemImage: "calendar") }
                if !fit.weather.isEmpty { Label(fit.weather, systemImage: "cloud.sun") }
            }
            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            if next.kind != "run", let here = next.place, let locations = loader.value?.locations, locations.count > 1 {
                placeMenu(here, locations)
            }
            if let swaps = next.swaps, !swaps.isEmpty {
                Text("Swapped for what's here: " + swaps.joined(separator: ", "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            if next.kind == "run" {
                Text(next.distanceKm > 0 ? "\(next.distanceKm.formatted()) km, easy pace" : "Easy pace")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
            } else {
                ForEach(next.exercises) { item in exerciseRow(item) }
            }
            HStack(spacing: Theme.Space.s) {
                Button { start(next) } label: {
                    Text(ready ? "Start" : "Start anyway").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent).tint(Theme.Palette.gym).foregroundStyle(Theme.Palette.background)
                if ready {
                    Button("Skip today") { skip(next) }.buttonStyle(.bordered).tint(Theme.Palette.textSecondary)
                }
            }
            .controlSize(.large)
        }
    }

    private func placeMenu(_ here: NextPlace, _ locations: [GymPlaceRecord]) -> some View {
        Menu {
            ForEach(locations) { location in
                Button {
                    trainToday(location.key)
                } label: {
                    if location.key == here.key { Label(location.name, systemImage: "checkmark") } else { Text(location.name) }
                }
            }
            if here.picked {
                Divider()
                Button("Back to the plan", systemImage: "arrow.uturn.backward") { trainToday(nil) }
            }
        } label: {
            Label(here.picked ? "Today at \(here.name)" : "At \(here.name)", systemImage: "mappin.and.ellipse")
                .font(Theme.Font.bodyStrong)
        }
        .tint(Theme.Palette.gym)
        .accessibilityHint("Train somewhere else today")
    }

    private func exerciseRow(_ item: SessionExercise) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(item.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                Spacer()
                if let symbol = Gym.changeSymbol(item.change) {
                    Image(systemName: symbol).foregroundStyle(item.change == "up" ? Theme.Palette.success : Theme.Palette.warning)
                }
                Text("\(item.sets) × \(Gym.reps(item.reps, exercise: item.name)) · \(Gym.weight(item.weightKg))")
                    .font(Theme.Font.body).monospacedDigit().foregroundStyle(Theme.Palette.textSecondary)
            }
            if !item.why.isEmpty { Text(item.why).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint) }
        }
        .accessibilityElement(children: .combine)
    }

    private func weekCard(_ week: GymWeek) -> some View {
        Card {
            SectionTitle(text: "This week · \(week.done) of \(week.target)")
            HStack {
                ForEach(week.days) { day in
                    VStack(spacing: Theme.Space.xs) {
                        Circle()
                            .fill(day.done ? Theme.Palette.gym : Theme.Palette.track)
                            .frame(width: 28, height: 28)
                            .overlay { if day.done { Image(systemName: "checkmark").font(Theme.Font.badge).foregroundStyle(Theme.Palette.background) } }
                        Text(day.label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    .frame(maxWidth: .infinity)
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("\(day.label), \(day.done ? "trained" : "no workout")")
                }
            }
        }
    }

    private func planCard(_ plan: TrainingPlanRecord) -> some View {
        Card {
            SectionTitle(text: "The plan")
            Text(plan.name).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
            Text("\(plan.daysPerWeek) days a week · \(plan.placeLabel)\(plan.goal.isEmpty ? "" : " · \(plan.goal)")")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            ForEach(plan.days) { day in
                VStack(alignment: .leading, spacing: 2) {
                    Text(day.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    Text(day.kind == "run" ? "\(day.minutes) min run" : day.exercises.map(\.name).joined(separator: ", "))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            HStack(spacing: Theme.Space.s) {
                Button("Edit plan", systemImage: "slider.horizontal.3") { editingPlan = true }
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.gym).foregroundStyle(Theme.Palette.background)
                    .disabled(loader.value?.library == nil)
                if loader.value?.locations != nil {
                    Button("Places", systemImage: "dumbbell") { showingPlaces = true }.buttonStyle(.bordered).tint(Theme.Palette.gym)
                }
            }
            .controlSize(.large)
            Text("Or ask the coach to write you a new one. They'll send a card to approve.")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }

    private func recentCard(_ recent: [WorkoutSummary]) -> some View {
        Card {
            SectionTitle(text: "Recent")
            ForEach(recent) { item in
                HStack(alignment: .top) {
                    Image(systemName: Gym.statusSymbol(item.status)).foregroundStyle(item.status == "done" ? Theme.Palette.gym : Theme.Palette.textFaint)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(item.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Text(summary(item)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    Spacer()
                }
                .contextMenu {
                    Button("Remove", systemImage: "trash", role: .destructive) { remove(item) }
                }
            }
        }
    }

    private func summary(_ item: WorkoutSummary) -> String {
        if item.status == "skipped" { return "\(item.day) · skipped" }
        var parts = [item.day, "\(item.minutes) min"]
        if item.kj > 0 { parts.append("\(item.kj) kJ") }
        if let top = item.top.first { parts.append("\(top.exercise) \(Gym.weight(top.weightKg))") }
        if item.shortened { parts.append("shortened") }
        return parts.joined(separator: " · ")
    }

    // MARK: Actions

    private func start(_ next: NextWorkout) {
        store.set(ActiveWorkout(from: next))
        showingWorkout = true
    }

    private func finish(_ workout: ActiveWorkout) {
        let today = Observatory.todayISO(.now)
        store.set(nil)
        showingWorkout = false
        loader.update { Gym.logged(workout, today: today, in: &$0) }
        Task { await app.logWorkout(workout); settle() }
    }

    private func skip(_ next: NextWorkout) {
        Task { await app.skipWorkout(dayKey: next.key); settle() }
    }

    private func remove(_ item: WorkoutSummary) {
        loader.update { $0.recent.removeAll { $0.id == item.id } }
        Task { await app.removeWorkout(item.id); settle() }
    }

    private func savePlan(_ draft: PlanDraft) {
        loader.update { screen in
            guard let plan = screen.plan else { return }
            let label = screen.locations?.first { $0.key == draft.place }?.name ?? plan.placeLabel
            screen.plan = draft.record(id: plan.id, placeLabel: label, writtenBy: plan.writtenBy)
        }
        Task { await app.editPlan(draft); settle() }
    }

    private func savePlace(_ place: GymPlaceRecord) {
        loader.update { screen in
            var locations = screen.locations ?? []
            if let index = locations.firstIndex(where: { $0.key == place.key }) { locations[index] = place } else { locations.append(place) }
            screen.locations = locations
        }
        Task { await app.savePlace(place); settle() }
    }

    private func removePlace(_ place: GymPlaceRecord) {
        loader.update { $0.locations?.removeAll { $0.key == place.key } }
        Task { await app.removePlace(place.key); settle() }
    }

    private func trainToday(_ key: String?) {
        loader.update { screen in
            guard var locations = screen.locations else { return }
            for index in locations.indices { locations[index].today = locations[index].key == key }
            screen.locations = locations
        }
        Task { await app.trainToday(at: key); settle() }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}
