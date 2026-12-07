import SwiftUI

/// The workout in progress: tick each set, nudge the weight or reps, and rest between sets.
/// Every change is kept on the phone at once, so closing the app loses nothing.
struct ActiveWorkoutView: View {
    @State var workout: ActiveWorkout
    let change: (ActiveWorkout) -> Void
    let finish: (ActiveWorkout) -> Void
    let cancel: () -> Void
    @State private var confirmingCancel = false
    @State private var restDone = 0
    private var store = WorkoutStore.shared

    var body: some View {
        NavigationStack {
            TimelineView(.periodic(from: .now, by: 1)) { context in
                ScrollView {
                    VStack(alignment: .leading, spacing: Theme.Space.m) {
                        if workout.kind == "run" {
                            runCard(now: context.date)
                        } else {
                            if let ends = workout.restEnds, ends > context.date { restBanner(left: Int(ends.timeIntervalSince(context.date).rounded(.up))) }
                            ForEach(workout.exercises.indices, id: \.self) { index in exerciseCard(index) }
                        }
                    }
                    .padding(Theme.Space.m)
                }
                .onChange(of: (workout.restEnds.map { $0 <= context.date }) ?? false) { _, ended in
                    if ended { workout.restEnds = nil; restDone += 1; save() }
                }
            }
            .background(Theme.Palette.background)
            .navigationTitle(workout.name)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { confirmingCancel = true }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Finish") { finish(workout) }
                        .disabled(workout.kind != "run" && workout.setsDone == 0)
                }
            }
            .confirmationDialog("Stop this workout without saving it?", isPresented: $confirmingCancel, titleVisibility: .visible) {
                Button("Stop and don't save", role: .destructive) { cancel() }
                Button("Keep going", role: .cancel) {}
            }
            .sensoryFeedback(.success, trigger: restDone)
            .onChange(of: store.active) { _, fromWatch in
                // A tick on the Watch shows here too.
                if let fromWatch, fromWatch.clientId == workout.clientId, fromWatch.isNewer(than: workout) { workout = fromWatch }
            }
        }
        .preferredColorScheme(.dark)
    }

    private func save() {
        workout.updatedAt = .now
        change(workout)
    }

    private func restBanner(left: Int) -> some View {
        Card(tint: Theme.Palette.gym.opacity(0.5)) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    SectionTitle(text: "Rest")
                    Text(Gym.clock(left)).font(Theme.Font.hero).monospacedDigit().foregroundStyle(Theme.Palette.textPrimary)
                }
                Spacer()
                Button("+30 s") { workout.restEnds = workout.restEnds?.addingTimeInterval(30); save() }.buttonStyle(.bordered)
                Button("Skip") { workout.restEnds = nil; save() }.buttonStyle(.bordered)
            }
            .tint(Theme.Palette.textPrimary)
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Rest, \(left) seconds left")
    }

    private func runCard(now: Date) -> some View {
        Card {
            SectionTitle(text: "Time")
            Text(Gym.clock(Int(now.timeIntervalSince(workout.startedAt))))
                .font(Theme.Font.hero).monospacedDigit().foregroundStyle(Theme.Palette.textPrimary)
            Text("Tap Finish when you're back.").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            Button { finish(workout) } label: {
                Text("Finish run").font(Theme.Font.bodyStrong).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).tint(Theme.Palette.gym).foregroundStyle(Theme.Palette.background).controlSize(.large)
        }
    }

    private func exerciseCard(_ index: Int) -> some View {
        let item = workout.exercises[index]
        return Card {
            Text(item.name).font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
            ForEach(item.sets.indices, id: \.self) { setIndex in
                setRow(exercise: index, set: setIndex)
            }
        }
    }

    private func setRow(exercise: Int, set: Int) -> some View {
        let item = workout.exercises[exercise]
        let row = item.sets[set]
        let bodyweight = item.stepKg == 0 && row.weightKg == 0
        return HStack(spacing: Theme.Space.s) {
            Text("\(row.setNo)").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textFaint).frame(width: 20)
            if bodyweight {
                Text("Bodyweight").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            } else {
                nudger(text: Gym.weight(row.weightKg), label: "weight",
                       down: { workout.nudgeWeight(exercise: exercise, set: set, up: false); save() },
                       up: { workout.nudgeWeight(exercise: exercise, set: set, up: true); save() })
            }
            nudger(text: Gym.reps(row.reps, exercise: item.name), label: "reps",
                   down: { workout.nudgeReps(exercise: exercise, set: set, up: false); save() },
                   up: { workout.nudgeReps(exercise: exercise, set: set, up: true); save() })
            Spacer(minLength: 0)
            Button {
                workout.toggle(exercise: exercise, set: set)
                save()
            } label: {
                Image(systemName: row.done ? "checkmark.circle.fill" : "circle")
                    .font(.system(size: 34)).foregroundStyle(row.done ? Theme.Palette.gym : Theme.Palette.textFaint)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(row.done ? "Set \(row.setNo) done" : "Tick set \(row.setNo)")
        }
        .opacity(row.done ? 0.75 : 1)
        .sensoryFeedback(.impact, trigger: row.done)
    }

    private func nudger(text: String, label: String, down: @escaping () -> Void, up: @escaping () -> Void) -> some View {
        HStack(spacing: 2) {
            Button(action: down) { Image(systemName: "minus") }.accessibilityLabel("Less \(label)")
            Text(text).font(Theme.Font.caption).monospacedDigit().foregroundStyle(Theme.Palette.textPrimary).frame(minWidth: 58)
            Button(action: up) { Image(systemName: "plus") }.accessibilityLabel("More \(label)")
        }
        .buttonStyle(.bordered).controlSize(.mini).tint(Theme.Palette.textSecondary)
    }
}
