import SwiftUI

/// Routes: "habits" opens the list, "routine:<id>" runs a routine.
enum HabitRoute {
    static let list = "habits"
    static func routine(_ id: Int) -> String { "routine:\(id)" }
    static func routineId(from value: String) -> Int? { value.hasPrefix("routine:") ? Int(value.dropFirst(8)) : nil }
}

enum HabitWords {
    static let slots: [(key: String, label: String)] = [("morning", "Morning"), ("midday", "Midday"), ("evening", "Evening"),
                                                         ("wind_down", "Wind-down"), ("any", "Any time")]

    static func slot(_ key: String) -> String { slots.first { $0.key == key }?.label ?? "Any time" }

    static func cadence(_ cadence: String) -> String {
        if cadence == "weekdays" { return "Weekdays" }
        if cadence.hasPrefix("x_per_week:"), let times = Int(cadence.dropFirst(11)) { return "\(times)× a week" }
        return "Every day"
    }

    static func streak(_ row: HabitRow) -> String {
        row.cadence.hasPrefix("x_per_week:") ? "\(row.streak) wk" : "\(row.streak)"
    }
}

/// Every habit and routine: tick today, see the week, add, edit or put one away.
struct HabitsView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<HabitBoard>(key: "habits", path: "api/v2/habits")
    @State private var editingHabit: HabitRow?
    @State private var editingRoutine: RoutineRow?
    @State private var adding: HabitEditor.Kind?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let board = loader.value {
                    routines(board)
                    habits(board)
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle("Habits")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            Menu {
                Button("New habit", systemImage: "checkmark.circle") { adding = .habit }
                Button("New routine", systemImage: "list.bullet.clipboard") { adding = .routine }
            } label: { Image(systemName: "plus") }
            .accessibilityLabel("Add")
        }
        .sheet(item: $adding) { kind in
            HabitEditor(kind: kind) { edit in add(kind, edit) }
        }
        .sheet(item: $editingHabit) { habit in
            HabitEditor(kind: .habit, habit: habit) { edit in change(habit: habit, edit) }
        }
        .sheet(item: $editingRoutine) { routine in
            HabitEditor(kind: .routine, routine: routine) { edit in change(routine: routine, edit) }
        }
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    @ViewBuilder private func routines(_ board: HabitBoard) -> some View {
        Card {
            SectionTitle(text: "Routines")
            if board.routines.isEmpty { Text("A routine is a timed list, like a morning or wind-down.").foregroundStyle(Theme.Palette.textSecondary) }
            ForEach(board.routines) { routine in
                HStack(spacing: Theme.Space.m) {
                    Image(systemName: routine.doneToday ? "checkmark.circle.fill" : "list.bullet.clipboard")
                        .font(.system(size: 24)).foregroundStyle(routine.doneToday ? Theme.Palette.success : Theme.Palette.accent)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(routine.title).font(Theme.Font.bodyStrong)
                        Text("\(HabitWords.slot(routine.timeSegment)) · \(routine.steps.count) steps · \(routine.minutes) min · \(routine.streak) in a row")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    }
                    Spacer()
                    if !routine.isLocal {
                        NavigationLink(value: HabitRoute.routine(routine.id)) {
                            Text(routine.doneToday ? "Again" : "Start").font(Theme.Font.caption)
                                .padding(.horizontal, 12).padding(.vertical, 6)
                                .background(Theme.Palette.accent.opacity(0.2), in: Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                }
                .contentShape(Rectangle())
                .contextMenu {
                    if !routine.isLocal {
                        Button("Edit", systemImage: "pencil") { editingRoutine = routine }
                        Button("Put away", systemImage: "archivebox") { change(routine: routine, HabitEdit(active: false)) }
                    }
                }
            }
        }
    }

    @ViewBuilder private func habits(_ board: HabitBoard) -> some View {
        Card {
            SectionTitle(text: "Habits")
            if board.habits.isEmpty { Text("Add a habit to tick off each day.").foregroundStyle(Theme.Palette.textSecondary) }
            ForEach(board.habits) { habit in
                HabitTickRow(habit: habit, showWeek: true) { tick(habit) }
                    .contextMenu {
                        if !habit.isLocal {
                            Button("Edit", systemImage: "pencil") { editingHabit = habit }
                            Button("Put away", systemImage: "archivebox") { change(habit: habit, HabitEdit(active: false)) }
                        }
                    }
            }
            Text("Touch and hold a habit or routine to edit it.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }

    // MARK: Changes: shown now, cached, queued

    private func change(_ edit: (inout HabitBoard) -> Void) {
        loader.update(edit)
        if let value = loader.value, let body = HabitBoard.cacheBody(value) { app.store(loader.key, body: body) }
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func tick(_ habit: HabitRow) {
        let done = !habit.doneToday
        if done { UINotificationFeedbackGenerator().notificationOccurred(.success) }
        change { board in board.setHabit(habit.id) { $0.setToday(done) } }
        Task { await app.setHabitDay(habit.id, done: done); await settle() }
    }

    private func add(_ kind: HabitEditor.Kind, _ edit: HabitEdit) {
        change { $0.add(kind, edit) }
        Task {
            if kind == .habit { await app.addHabit(edit) } else { await app.addRoutine(edit) }
            await settle()
        }
    }

    private func change(habit: HabitRow, _ edit: HabitEdit) {
        change { $0.apply(edit, toHabit: habit.id) }
        Task { await app.editHabit(habit.id, edit); await settle() }
    }

    private func change(routine: RoutineRow, _ edit: HabitEdit) {
        change { $0.apply(edit, toRoutine: routine.id) }
        Task { await app.editRoutine(routine.id, edit); await settle() }
    }
}

/// A habit with its tick, streak and (optionally) the last seven days.
struct HabitTickRow: View {
    let habit: HabitRow
    var showWeek = false
    let tick: () -> Void

    var body: some View {
        HStack(spacing: Theme.Space.m) {
            Button(action: tick) {
                Image(systemName: habit.doneToday ? "checkmark.circle.fill" : "circle")
                    .font(.system(size: 26))
                    .foregroundStyle(habit.doneToday ? Theme.Palette.success : Theme.Palette.textSecondary)
                    .contentTransition(.symbolEffect(.replace))
            }
            .buttonStyle(.plain)
            .disabled(habit.isLocal)
            .accessibilityLabel(habit.doneToday ? "\(habit.title), done today" : "Tick \(habit.title)")
            VStack(alignment: .leading, spacing: 2) {
                Text(habit.title).font(Theme.Font.body)
                    .foregroundStyle(habit.doneToday ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                Text(habit.isLocal ? "waiting to sync" : "\(HabitWords.cadence(habit.cadence)) · \(HabitWords.slot(habit.timeSegment))")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                if showWeek {
                    HStack(spacing: 4) {
                        ForEach(Array(habit.week.enumerated()), id: \.offset) { _, done in
                            Circle().fill(done ? Theme.Palette.success : Theme.Palette.track).frame(width: 8, height: 8)
                        }
                    }
                    .accessibilityLabel("\(habit.week.filter { $0 }.count) of the last 7 days")
                }
            }
            Spacer()
            if habit.streak > 0 {
                Label(HabitWords.streak(habit), systemImage: "flame.fill")
                    .font(Theme.Font.badge).foregroundStyle(Theme.Palette.warning)
                    .accessibilityLabel("\(habit.streak) in a row")
            }
        }
        .animation(.smooth, value: habit.doneToday)
    }
}

// MARK: - Local edits (pure, so they're tested)

extension HabitBoard {
    mutating func setHabit(_ id: Int, _ change: (inout HabitRow) -> Void) {
        guard let index = habits.firstIndex(where: { $0.id == id }) else { return }
        change(&habits[index])
    }

    mutating func setRoutine(_ id: Int, _ change: (inout RoutineRow) -> Void) {
        guard let index = routines.firstIndex(where: { $0.id == id }) else { return }
        change(&routines[index])
    }

    mutating func add(_ kind: HabitEditor.Kind, _ edit: HabitEdit) {
        let id = AppModel.localId()
        let title = edit.title ?? "New"
        if kind == .habit {
            habits.append(HabitRow(id: id, title: title, cadence: edit.cadence ?? "daily", timeSegment: edit.timeSegment ?? "any",
                                   room: nil, active: true, streak: 0, bestStreak: 0, doneToday: false, dueToday: true,
                                   scheduledToday: true, fitsNow: false, week: Array(repeating: false, count: 7)))
        } else {
            let steps = edit.steps ?? []
            routines.append(RoutineRow(id: id, title: title, cadence: edit.cadence ?? "daily", timeSegment: edit.timeSegment ?? "morning",
                                       room: nil, active: true, steps: steps, minutes: steps.reduce(0) { $0 + $1.minutes },
                                       streak: 0, bestStreak: 0, doneToday: false, dueToday: true, scheduledToday: true, fitsNow: false))
        }
    }

    mutating func apply(_ edit: HabitEdit, toHabit id: Int) {
        if edit.active == false { habits.removeAll { $0.id == id }; return }
        setHabit(id) { row in
            if let title = edit.title { row.title = title }
            if let cadence = edit.cadence { row.cadence = cadence }
            if let slot = edit.timeSegment { row.timeSegment = slot }
        }
    }

    mutating func apply(_ edit: HabitEdit, toRoutine id: Int) {
        if edit.active == false { routines.removeAll { $0.id == id }; return }
        setRoutine(id) { row in
            if let title = edit.title { row.title = title }
            if let cadence = edit.cadence { row.cadence = cadence }
            if let slot = edit.timeSegment { row.timeSegment = slot }
            if let steps = edit.steps { row.steps = steps; row.minutes = steps.reduce(0) { $0 + $1.minutes } }
        }
    }

    static func cacheBody(_ value: HabitBoard) -> Data? {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try? encoder.encode(value)
    }
}
