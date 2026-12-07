import SwiftUI

/// Edit the training plan on the phone: days a week, where, each day's exercises, sets, reps and weights.
/// His own edit, so it acts straight away when he saves (no card). Exercises a place can't do are swapped on the ship.
struct PlanEditorView: View {
    @State var draft: PlanDraft
    let places: [GymPlaceRecord]
    let library: [LibraryExercise]
    let labels: [GymChoice]
    let save: (PlanDraft) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Plan") {
                    TextField("Name", text: $draft.name)
                    Stepper("\(draft.daysPerWeek) day\(draft.daysPerWeek == 1 ? "" : "s") a week", value: $draft.daysPerWeek, in: 1...7)
                    if !places.isEmpty {
                        Picker("Where", selection: $draft.place) {
                            ForEach(places) { Text($0.name).tag($0.key) }
                        }
                    }
                    TextField("Goal (optional)", text: $draft.goal, axis: .vertical)
                }
                Section {
                    ForEach($draft.days) { $day in
                        NavigationLink {
                            DayEditorView(day: $day, planPlace: draft.place, places: places, library: library, labels: labels)
                        } label: {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(day.name).font(Theme.Font.bodyStrong)
                                Text(day.summary).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                            }
                        }
                    }
                    .onMove { draft.days.move(fromOffsets: $0, toOffset: $1) }
                    .onDelete { draft.days.remove(atOffsets: $0) }
                    Button("Add a workout day", systemImage: "plus") { draft.addDay(run: false) }
                    Button("Add a run", systemImage: "figure.run") { draft.addDay(run: true) }
                } header: {
                    HStack {
                        Text("Days, in the order they come round")
                        Spacer()
                        EditButton().textCase(nil)
                    }
                } footer: {
                    Text("Tap Edit to reorder, swipe to remove. If a place doesn't have the kit for an exercise, it's swapped for one it can do.")
                }
                if let problem = draft.problem {
                    Section { Text(problem).foregroundStyle(Theme.Palette.warning) }
                }
            }
            .tint(Theme.Palette.gym)
            .navigationTitle("Edit plan")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(draft); dismiss() }.disabled(draft.problem != nil)
                }
            }
        }
    }
}

/// One day: its name, where, and its exercises.
struct DayEditorView: View {
    @Binding var day: DayDraft
    let planPlace: String
    let places: [GymPlaceRecord]
    let library: [LibraryExercise]
    let labels: [GymChoice]
    @State private var adding = false

    private var equipment: [String]? { GymKit.equipment(for: day.place.isEmpty ? planPlace : day.place, in: places) }

    var body: some View {
        Form {
            Section {
                TextField("Name", text: $day.name)
                if places.count > 1 {
                    Picker("Where", selection: $day.place) {
                        Text("Same as the plan").tag("")
                        ForEach(places) { Text($0.name).tag($0.key) }
                    }
                }
                Stepper("About \(day.minutes) min", value: $day.minutes, in: 10...180, step: 5)
                if day.kind == "run" {
                    Toggle("Outside (check the weather)", isOn: $day.outdoor)
                    Stepper(day.distanceKm > 0 ? "\(day.distanceKm.formatted()) km" : "No set distance", value: $day.distanceKm, in: 0...42, step: 0.5)
                }
            }
            if day.kind != "run" {
                Section("Exercises") {
                    ForEach($day.exercises) { $item in
                        NavigationLink {
                            ExerciseEditorView(item: $item,
                                               alternatives: GymKit.alternatives(to: item.name, in: library, equipment: equipment))
                        } label: {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(item.name).font(Theme.Font.bodyStrong)
                                Text("\(item.sets) × \(Gym.reps(item.reps, exercise: item.name)) · \(Gym.weight(item.weightKg))")
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                                if let missing = GymKit.missing(item.name, in: library, equipment: equipment, labels: labels) {
                                    Text("\(missing); it'll be swapped").font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                                }
                            }
                        }
                    }
                    .onMove { day.exercises.move(fromOffsets: $0, toOffset: $1) }
                    .onDelete { day.exercises.remove(atOffsets: $0) }
                    Button("Add an exercise", systemImage: "plus") { adding = true }
                }
            }
        }
        .tint(Theme.Palette.gym)
        .navigationTitle(day.name.isEmpty ? "Day" : day.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { if day.kind != "run" { EditButton() } }
        .sheet(isPresented: $adding) {
            ExercisePickerView(library: library, equipment: equipment, taken: day.exercises.map(\.name)) { day.exercises.append($0) }
        }
    }
}

/// Sets, reps, weight and rest for one exercise, and what to swap it for.
struct ExerciseEditorView: View {
    @Binding var item: ExerciseDraft
    let alternatives: [LibraryExercise]

    var body: some View {
        Form {
            Section {
                TextField("Name", text: $item.name)
                Stepper("\(item.sets) set\(item.sets == 1 ? "" : "s")", value: $item.sets, in: 1...10)
                Stepper(Gym.reps(item.reps, exercise: item.name), value: $item.reps, in: 1...60)
                Stepper(item.weightKg > 0 ? Gym.weight(item.weightKg) : "Bodyweight", value: $item.weightKg, in: 0...400,
                        step: item.stepKg > 0 ? item.stepKg : 2.5)
                Stepper("Rest \(Gym.clock(item.restS))", value: $item.restS, in: 15...600, step: 15)
            } footer: {
                Text("The weight is where it starts. After that, the Gym's rules move it up when every rep is there.")
            }
            if !alternatives.isEmpty {
                Section("Swap for") {
                    ForEach(alternatives) { option in
                        Button {
                            item.swap(to: option)
                        } label: {
                            HStack {
                                Text(option.name).foregroundStyle(Theme.Palette.textPrimary)
                                Spacer()
                                Text(GymKit.load(option))
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                            }
                        }
                    }
                }
            }
        }
        .tint(Theme.Palette.gym)
        .navigationTitle(item.name)
        .navigationBarTitleDisplayMode(.inline)
    }
}

/// Pick an exercise to add: the ones this place can do, by movement, or type your own.
struct ExercisePickerView: View {
    let library: [LibraryExercise]
    let equipment: [String]?
    let taken: [String]
    let add: (ExerciseDraft) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var showAll = false
    @State private var custom = ""

    private var shown: [LibraryExercise] {
        library.filter { item in !taken.contains(item.name) && (showAll || equipment.map { GymKit.fits(item, $0) } ?? true) }
    }

    private var groups: [(String, [LibraryExercise])] {
        var order: [String] = []
        var byPattern: [String: [LibraryExercise]] = [:]
        for item in shown {
            if byPattern[item.patternLabel] == nil { order.append(item.patternLabel) }
            byPattern[item.patternLabel, default: []].append(item)
        }
        return order.map { ($0, byPattern[$0] ?? []) }
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    HStack {
                        TextField("Your own exercise", text: $custom)
                        Button("Add") {
                            add(ExerciseDraft(name: custom.trimmingCharacters(in: .whitespaces), sets: 3, reps: 10, weightKg: 0, stepKg: 2.5, restS: 90))
                            dismiss()
                        }
                        .disabled(custom.trimmingCharacters(in: .whitespaces).isEmpty)
                    }
                    if equipment != nil { Toggle("Show ones this place can't do", isOn: $showAll) }
                }
                ForEach(groups, id: \.0) { group in
                    Section(group.0) {
                        ForEach(group.1) { item in
                            Button {
                                add(ExerciseDraft(item))
                                dismiss()
                            } label: {
                                HStack {
                                    Text(item.name).foregroundStyle(Theme.Palette.textPrimary)
                                    Spacer()
                                    Text(GymKit.load(item))
                                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                                }
                            }
                        }
                    }
                }
            }
            .tint(Theme.Palette.gym)
            .navigationTitle("Add an exercise")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
    }
}

/// The places he trains and the kit at each. Changing the kit swaps what the plan can't do there.
struct PlacesView: View {
    let places: [GymPlaceRecord]
    let labels: [GymChoice]
    let save: (GymPlaceRecord) -> Void
    let remove: (GymPlaceRecord) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var editing: GymPlaceRecord?

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach(places) { place in
                        Button { editing = place } label: {
                            VStack(alignment: .leading, spacing: 2) {
                                HStack {
                                    Text(place.name).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                                    if place.inPlan { Text("In the plan").font(Theme.Font.caption).foregroundStyle(Theme.Palette.gym) }
                                }
                                Text(place.equipmentLabels.isEmpty ? "Bodyweight only" : place.equipmentLabels.joined(separator: ", "))
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                            }
                        }
                    }
                    .onDelete { offsets in
                        guard places.count - offsets.count >= 1 else { return }
                        offsets.map { places[$0] }.forEach(remove)
                    }
                    Button("Add a place", systemImage: "plus") {
                        editing = GymPlaceRecord(key: GymKit.newPlaceKey(), name: "", kind: "gym", equipment: [], equipmentLabels: [],
                                                 today: false, inPlan: false)
                    }
                } footer: {
                    Text("Tick what each place has. Exercises a place can't do are swapped for ones it can.")
                }
            }
            .tint(Theme.Palette.gym)
            .navigationTitle("Places and equipment")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .sheet(item: $editing) { place in
                PlaceEditorView(place: place, labels: labels) { save($0) }
            }
        }
    }
}

struct PlaceEditorView: View {
    @State var place: GymPlaceRecord
    let labels: [GymChoice]
    let save: (GymPlaceRecord) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                TextField("Name (say, Home or Fitness First)", text: $place.name)
                Picker("Kind", selection: $place.kind) {
                    Text("A gym").tag("gym")
                    Text("Home or elsewhere").tag("home")
                }
                Section("What it has") {
                    ForEach(labels, id: \.key) { choice in
                        Toggle(choice.label, isOn: Binding(
                            get: { place.equipment.contains(choice.key) },
                            set: { on in
                                place.equipment.removeAll { $0 == choice.key }
                                if on { place.equipment.append(choice.key) }
                            }))
                    }
                }
            }
            .tint(Theme.Palette.gym)
            .navigationTitle(place.name.isEmpty ? "New place" : place.name)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        place.name = place.name.trimmingCharacters(in: .whitespaces)
                        place.equipmentLabels = labels.filter { place.equipment.contains($0.key) }.map(\.label)
                        save(place)
                        dismiss()
                    }
                    .disabled(place.name.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
        }
    }
}
