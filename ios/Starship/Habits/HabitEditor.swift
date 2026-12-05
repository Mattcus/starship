import SwiftUI

/// Add or edit a habit or a routine. Hands back only what changed (or everything, for a new one).
struct HabitEditor: View {
    enum Kind: String, Identifiable { case habit, routine; var id: String { rawValue } }

    @Environment(\.dismiss) private var dismiss
    let kind: Kind
    var habit: HabitRow?
    var routine: RoutineRow?
    let save: (HabitEdit) -> Void

    @State private var title = ""
    @State private var repeats = "daily"
    @State private var perWeek = 3
    @State private var slot = "any"
    @State private var steps: [RoutineStep] = []
    @State private var loaded = false

    private var isNew: Bool { habit == nil && routine == nil }
    private var cadence: String { repeats == "x_per_week" ? "x_per_week:\(perWeek)" : repeats }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(kind == .habit ? "Stretch for 5 minutes" : "Morning routine", text: $title)
                    Picker("Repeats", selection: $repeats) {
                        Text("Every day").tag("daily")
                        Text("Weekdays").tag("weekdays")
                        Text("Times a week").tag("x_per_week")
                    }
                    if repeats == "x_per_week" {
                        Stepper("\(perWeek)× a week", value: $perWeek, in: 1...7)
                    }
                    Picker("When", selection: $slot) {
                        ForEach(HabitWords.slots, id: \.key) { Text($0.label).tag($0.key) }
                    }
                } footer: {
                    Text("It shows on the Bridge when this part of the day comes round.")
                }
                if kind == .routine {
                    Section {
                        ForEach($steps.indices, id: \.self) { index in
                            HStack {
                                TextField("Step", text: $steps[index].title)
                                Stepper("\(steps[index].minutes) min", value: $steps[index].minutes, in: 0...120)
                                    .fixedSize()
                            }
                        }
                        .onMove { steps.move(fromOffsets: $0, toOffset: $1) }
                        .onDelete { steps.remove(atOffsets: $0) }
                        Button("Add a step", systemImage: "plus") { steps.append(RoutineStep(title: "", minutes: 5)) }
                    } header: {
                        Text("Steps")
                    } footer: {
                        Text("\(totalMinutes) minutes in all. Drag to reorder, swipe to remove.")
                    }
                }
            }
            .navigationTitle(isNew ? (kind == .habit ? "New habit" : "New routine") : "Edit")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save(edit); dismiss() }.disabled(trimmed.isEmpty)
                }
            }
            .onAppear(perform: load)
        }
    }

    private var trimmed: String { title.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var cleanSteps: [RoutineStep] {
        steps.compactMap { step in
            let title = step.title.trimmingCharacters(in: .whitespacesAndNewlines)
            return title.isEmpty ? nil : RoutineStep(title: title, minutes: step.minutes)
        }
    }
    private var totalMinutes: Int { cleanSteps.reduce(0) { $0 + $1.minutes } }

    private func load() {
        guard !loaded else { return }
        loaded = true
        let current = habit.map { ($0.title, $0.cadence, $0.timeSegment) } ?? routine.map { ($0.title, $0.cadence, $0.timeSegment) }
        if let (title, cadence, segment) = current {
            self.title = title
            slot = segment
            if cadence.hasPrefix("x_per_week:") { repeats = "x_per_week"; perWeek = Int(cadence.dropFirst(11)) ?? 3 } else { repeats = cadence }
        } else if kind == .routine {
            slot = "morning"
        }
        steps = routine?.steps ?? (kind == .routine ? [RoutineStep(title: "", minutes: 5)] : [])
    }

    var edit: HabitEdit {
        var edit = HabitEdit()
        let old = habit.map { ($0.title, $0.cadence, $0.timeSegment) } ?? routine.map { ($0.title, $0.cadence, $0.timeSegment) }
        if old?.0 != trimmed { edit.title = trimmed }
        if old?.1 != cadence { edit.cadence = cadence }
        if old?.2 != slot { edit.timeSegment = slot }
        if kind == .routine, routine?.steps != cleanSteps { edit.steps = cleanSteps }
        return edit
    }
}

/// Runs a routine one step at a time with a countdown, then logs it as done.
struct RoutinePlayerView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    let id: Int
    @State private var loader = ScreenLoader<HabitBoard>(key: "habits", path: "api/v2/habits")
    @State private var index = 0
    @State private var startedAt = Date.now
    @State private var stepStartedAt = Date.now
    @State private var finished = false

    var body: some View {
        Group {
            if let routine = loader.value?.routines.first(where: { $0.id == id }) {
                player(routine)
            } else if let message = loader.errorMessage {
                Text(message).foregroundStyle(Theme.Palette.textSecondary).padding()
            } else {
                ProgressView().tint(Theme.Palette.accent)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle(loader.value?.routines.first { $0.id == id }?.title ?? "Routine")
        .toolbarTitleDisplayMode(.inline)
        .task { await loader.load(using: app) }
    }

    @ViewBuilder private func player(_ routine: RoutineRow) -> some View {
        if finished || routine.steps.isEmpty {
            VStack(spacing: Theme.Space.m) {
                Image(systemName: "checkmark.seal.fill").font(.system(size: 64)).foregroundStyle(Theme.Palette.success)
                Text(routine.steps.isEmpty ? "This routine has no steps yet." : "Routine done").font(Theme.Font.title)
                if finished { Text("\(Self.elapsed(since: startedAt)) min · \(routine.streak + (routine.doneToday ? 0 : 1)) in a row").foregroundStyle(Theme.Palette.textSecondary) }
                Button("Back") { dismiss() }.buttonStyle(.borderedProminent).tint(Theme.Palette.accent)
            }
        } else {
            let step = routine.steps[min(index, routine.steps.count - 1)]
            VStack(spacing: Theme.Space.l) {
                Text("Step \(index + 1) of \(routine.steps.count)").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                Text(step.title).font(Theme.Font.title).multilineTextAlignment(.center)
                TimelineView(.periodic(from: stepStartedAt, by: 1)) { context in
                    let left = Double(step.minutes * 60) - context.date.timeIntervalSince(stepStartedAt)
                    VStack(spacing: Theme.Space.s) {
                        Text(Self.clock(left)).font(Theme.Font.hero).monospacedDigit()
                            .foregroundStyle(left < 0 ? Theme.Palette.warning : Theme.Palette.textPrimary)
                        ProgressView(value: min(1, max(0, 1 - left / Double(max(step.minutes * 60, 1))))).tint(Theme.Palette.accent)
                    }
                }
                HStack(spacing: Theme.Space.m) {
                    if index > 0 {
                        Button("Back") { move(-1) }.buttonStyle(.bordered)
                    }
                    Button(index + 1 < routine.steps.count ? "Next step" : "Finish") {
                        if index + 1 < routine.steps.count { move(1) } else { finish(routine) }
                    }
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.accent)
                }
                VStack(alignment: .leading, spacing: Theme.Space.xs) {
                    ForEach(Array(routine.steps.enumerated()), id: \.offset) { offset, row in
                        Label(row.title, systemImage: offset < index ? "checkmark.circle.fill" : (offset == index ? "circle.inset.filled" : "circle"))
                            .font(Theme.Font.caption)
                            .foregroundStyle(offset == index ? Theme.Palette.textPrimary : Theme.Palette.textFaint)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(Theme.Space.l)
        }
    }

    private func move(_ by: Int) {
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        withAnimation(.snappy) { index += by; stepStartedAt = .now }
    }

    private func finish(_ routine: RoutineRow) {
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        let minutes = Self.elapsed(since: startedAt)
        withAnimation(.snappy) { finished = true }
        if !routine.doneToday {
            loader.update { board in board.setRoutine(id) { $0.doneToday = true; $0.dueToday = false; $0.streak += 1 } }
            if let value = loader.value, let body = HabitBoard.cacheBody(value) { app.store(loader.key, body: body) }
        }
        Task { await app.setRoutineDay(id, done: true, minutes: minutes) }
    }

    static func elapsed(since start: Date) -> Int { max(1, Int((Date.now.timeIntervalSince(start) / 60).rounded())) }

    static func clock(_ seconds: Double) -> String {
        let whole = Int(abs(seconds).rounded())
        return (seconds < 0 ? "+" : "") + String(format: "%d:%02d", whole / 60, whole % 60)
    }
}
