import SwiftUI

/// Home: the workout in progress, or the next one from the plan, ready to start.
struct WatchHomeView: View {
    @Environment(WatchModel.self) private var model

    var body: some View {
        NavigationStack {
            if let workout = model.active {
                WatchWorkoutView(workout: workout)
            } else if let ready = model.ready {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("NEXT UP").font(.caption2.weight(.bold)).foregroundStyle(WatchPalette.faint)
                        Text(ready.name).font(.title3.weight(.bold))
                        Text(ready.kind == "run" ? "Run" : "\(ready.exercises.count) exercises · \(ready.setsTotal) sets")
                            .font(.footnote).foregroundStyle(WatchPalette.faint)
                        Button("Start") { model.begin() }
                            .tint(WatchPalette.gym)
                            .buttonStyle(.borderedProminent)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .navigationTitle("Gym")
            } else {
                VStack(spacing: 8) {
                    Image(systemName: "figure.strengthtraining.traditional").font(.title).foregroundStyle(WatchPalette.gym)
                    Text(model.phoneSeen ? "Nothing to start. Open the Gym on your phone." : "Open Starship on your phone once to link up.")
                        .font(.footnote).multilineTextAlignment(.center).foregroundStyle(WatchPalette.faint)
                }
                .navigationTitle("Gym")
            }
        }
    }
}

/// The workout on the wrist: the current set, big. Tap Done; rest counts down and the wrist taps when it's time.
struct WatchWorkoutView: View {
    @Environment(WatchModel.self) private var model
    let workout: ActiveWorkout
    @State private var confirmingStop = false

    var body: some View {
        TimelineView(.periodic(from: .now, by: 1)) { context in
            Group {
                if workout.kind == "run" {
                    runFace(now: context.date)
                } else if let ends = workout.restEnds, ends > context.date {
                    restFace(left: Int(ends.timeIntervalSince(context.date).rounded(.up)))
                } else if let current = workout.current {
                    setFace(current)
                } else {
                    doneFace
                }
            }
            .onChange(of: workout.restEnds.map { $0 <= context.date } ?? false) { _, ended in
                if ended { model.restEnded() }
            }
        }
        .navigationTitle(workout.name)
        .toolbar {
            ToolbarItem(placement: .topBarLeading) {
                Button("Stop", systemImage: "xmark") { confirmingStop = true }
            }
        }
        .confirmationDialog("Stop without saving?", isPresented: $confirmingStop) {
            Button("Stop and don't save", role: .destructive) { model.stop() }
        }
    }

    private func setFace(_ current: (exercise: Int, set: Int)) -> some View {
        let item = workout.exercises[current.exercise]
        let row = item.sets[current.set]
        return ScrollView {
            VStack(spacing: 6) {
                Text(item.name).font(.headline).lineLimit(2).multilineTextAlignment(.center)
                Text("Set \(row.setNo) of \(item.sets.count)").font(.caption2).foregroundStyle(WatchPalette.faint)
                HStack(spacing: 4) {
                    if row.weightKg > 0 || item.stepKg > 0 {
                        Button { model.nudge(exercise: current.exercise, set: current.set, weightUp: false) } label: { Image(systemName: "minus") }
                            .buttonStyle(.bordered).frame(width: 36).accessibilityLabel("Less weight")
                    }
                    VStack(spacing: 0) {
                        Text(WorkoutFormat.weight(row.weightKg)).font(.title3.weight(.heavy)).monospacedDigit().minimumScaleFactor(0.6)
                        Text("× \(WorkoutFormat.reps(row.reps, exercise: item.name))").font(.footnote).foregroundStyle(WatchPalette.faint)
                    }
                    .frame(maxWidth: .infinity)
                    if row.weightKg > 0 || item.stepKg > 0 {
                        Button { model.nudge(exercise: current.exercise, set: current.set, weightUp: true) } label: { Image(systemName: "plus") }
                            .buttonStyle(.bordered).frame(width: 36).accessibilityLabel("More weight")
                    }
                }
                Button { model.tick(exercise: current.exercise, set: current.set) } label: {
                    Label("Done", systemImage: "checkmark").font(.headline).frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent).tint(WatchPalette.gym).foregroundStyle(WatchPalette.ink)
                ProgressView(value: Double(workout.setsDone), total: Double(max(workout.setsTotal, 1))).tint(WatchPalette.gym)
                Text("\(workout.setsDone) of \(workout.setsTotal) sets").font(.caption2).foregroundStyle(WatchPalette.faint)
                if workout.setsDone > 0 {
                    Button("Finish early") { model.finish() }.font(.footnote)
                }
            }
        }
    }

    private func restFace(left: Int) -> some View {
        VStack(spacing: 6) {
            Text("REST").font(.caption2.weight(.bold)).foregroundStyle(WatchPalette.faint)
            Text(WorkoutFormat.clock(left)).font(.system(size: 44, weight: .heavy, design: .rounded)).monospacedDigit()
            if let next = workout.current {
                Text("Next: \(workout.exercises[next.exercise].name)").font(.footnote).foregroundStyle(WatchPalette.faint).lineLimit(1)
            }
            Button("Skip rest") { model.skipRest() }.buttonStyle(.bordered)
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Rest, \(left) seconds left")
    }

    private var doneFace: some View {
        VStack(spacing: 8) {
            Image(systemName: "checkmark.seal.fill").font(.largeTitle).foregroundStyle(WatchPalette.done)
            Text("All \(workout.setsTotal) sets done").font(.headline)
            Button("Finish") { model.finish() }.buttonStyle(.borderedProminent).tint(WatchPalette.gym).foregroundStyle(WatchPalette.ink)
        }
    }

    private func runFace(now: Date) -> some View {
        VStack(spacing: 8) {
            Text(WorkoutFormat.clock(Int(now.timeIntervalSince(workout.startedAt)))).font(.system(size: 40, weight: .heavy, design: .rounded)).monospacedDigit()
            Button("Finish run") { model.finish() }.buttonStyle(.borderedProminent).tint(WatchPalette.gym).foregroundStyle(WatchPalette.ink)
        }
    }
}
