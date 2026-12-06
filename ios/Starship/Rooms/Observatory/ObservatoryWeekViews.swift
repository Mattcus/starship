import SwiftUI

/// The Observatory, slice B: the week's load and rest, the captain's log, the wins log and wind-down.
/// Every change shows straight away and is queued, so it all works offline.
extension ObservatoryRoomView {
    var restBinding: Binding<Bool> {
        Binding(get: { restDay != nil }, set: { if !$0 { restDay = nil } })
    }

    // MARK: The week

    func weekCard(_ screen: ObservatoryScreen, load: WeekLoad) -> some View {
        Card {
            SectionTitle(text: "Your week")
            Text(load.heavyDays == 0 ? "Nothing too heavy this week." :
                    "\(load.heavyDays) heavy day\(load.heavyDays == 1 ? "" : "s") ahead. Tap a day to plan some rest.")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            HStack(alignment: .bottom, spacing: Theme.Space.xs) {
                ForEach(load.days) { day in
                    Button { restDay = day } label: { LoadBar(day: day) }
                        .buttonStyle(.plain)
                        .accessibilityLabel("\(Observatory.dayName(day.date)): \(Observatory.levelWords[day.level] ?? day.level). \(day.summary)")
                        .accessibilityHint("Plan an evening off or a rest day")
                }
            }
            .frame(height: 118)
            ForEach(load.days.filter { !$0.rest.isEmpty }) { day in
                ForEach(day.rest, id: \.id) { rest in restRow(day, rest) }
            }
            if !load.couldGive.isEmpty {
                Divider().overlay(Theme.Palette.displayEdge)
                Text("Could give on the heavy days").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                ForEach(load.couldGive) { option in giveRow(option) }
            }
        }
    }

    private func restRow(_ day: LoadDay, _ rest: LoadRest) -> some View {
        HStack(spacing: Theme.Space.s) {
            Image(systemName: "moon.zzz.fill").foregroundStyle(Theme.Palette.calmGlow).frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text("\(rest.title), \(Observatory.dayName(day.date))").font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                Text(rest.status == "approved" ? "Confirmed. The crew stay quiet." : "Waiting for you to confirm")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            Spacer()
            if rest.status == "proposed" {
                Button("Confirm") { answerRest(rest.id, accept: true) }.buttonStyle(.bordered).tint(Theme.Palette.calmGlow)
                Button { answerRest(rest.id, accept: false) } label: { Image(systemName: "xmark") }
                    .buttonStyle(.bordered).tint(Theme.Palette.textSecondary).accessibilityLabel("Skip it")
            }
        }
        .font(Theme.Font.caption)
    }

    private func giveRow(_ option: GiveOption) -> some View {
        HStack(spacing: Theme.Space.s) {
            Image(systemName: option.kind == "move" ? "arrow.right.circle" : "xmark.circle").foregroundStyle(Theme.Palette.loadHeavy).frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(option.title).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).lineLimit(2)
                Text("\(Observatory.dayName(option.from)) · \(option.detail)").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            Spacer()
            Button(option.label) { give(option) }.buttonStyle(.bordered).tint(Theme.Palette.textPrimary).font(Theme.Font.caption)
        }
    }

    private func give(_ option: GiveOption) {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        loader.update { $0.load?.couldGive.removeAll { $0.id == option.id } }
        Task {
            if option.kind == "move", let task = option.taskId, let to = option.to {
                await app.moveMission(task, to: to)
            } else if let block = option.blockId {
                await app.answerBlock(block, accept: false)
            }
            await settle()
        }
    }

    func planRest(_ day: LoadDay, kind: String) {
        UIImpactFeedbackGenerator(style: .soft).impactOccurred()
        let title = loader.value?.restOptions?.first { $0.key == kind }?.label ?? "Rest"
        loader.update { screen in
            guard let index = screen.load?.days.firstIndex(where: { $0.date == day.date }), screen.load?.days[index].rest.isEmpty == true else { return }
            screen.load?.days[index].rest = [LoadRest(id: AppModel.localId(), title: title, status: "proposed")]
        }
        restDay = nil
        Task { await app.planRest(on: day.date, kind: kind); await settle() }
    }

    private func answerRest(_ id: Int, accept: Bool) {
        loader.update { screen in
            guard let days = screen.load?.days else { return }
            for index in days.indices {
                if accept {
                    screen.load?.days[index].rest = days[index].rest.map { $0.id == id ? LoadRest(id: $0.id, title: $0.title, status: "approved") : $0 }
                } else {
                    screen.load?.days[index].rest.removeAll { $0.id == id }
                }
            }
        }
        guard id > 0 else { return }  // not on the ship yet; the refresh brings the real one
        Task { await app.answerBlock(id, accept: accept); await settle() }
    }

    // MARK: Captain's log

    func logCard(_ screen: ObservatoryScreen) -> some View {
        Card {
            HStack {
                SectionTitle(text: "Captain's log")
                Spacer()
                if !(screen.log ?? []).isEmpty {
                    Button("All entries") { showingLog = true }.font(Theme.Font.caption).tint(Theme.Palette.calmGlow)
                }
            }
            if let prompt = screen.logPrompt {
                HStack(alignment: .firstTextBaseline) {
                    Text(prompt).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.calmGlow)
                    Spacer()
                    Button("Not today") {
                        loader.update { $0.logPrompt = nil }
                        Task { await app.hideLogPrompt(); await settle() }
                    }
                    .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
                }
            }
            TextField(screen.logPrompt == nil ? "A line about today…" : "A line or two…", text: $logText, axis: .vertical)
                .lineLimit(1...6)
                .font(Theme.Font.body)
                .padding(Theme.Space.s)
                .background(Theme.Palette.track, in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
            if !logText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                Button { saveEntry() } label: { Label("Save to the log", systemImage: "book.closed").frame(maxWidth: .infinity) }
                    .buttonStyle(.borderedProminent).tint(Theme.Palette.calm)
            }
            ForEach((screen.log ?? []).prefix(2)) { entry in LogEntryRow(entry: entry) }
        }
    }

    private func saveEntry() {
        let text = logText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        let entry = LogEntryRecord(id: AppModel.localId(), text: text, day: Observatory.todayISO(), createdAt: ISO8601DateFormatter().string(from: .now))
        loader.update { screen in
            screen.log = [entry] + (screen.log ?? [])
            screen.logPrompt = nil
        }
        logText = ""
        Task { await app.addLogEntry(text); await settle() }
    }

    func archiveEntry(_ id: Int) {
        loader.update { $0.log?.removeAll { $0.id == id } }
        guard id > 0 else { return }
        Task { await app.editLogEntry(id, archived: true); await settle() }
    }

    // MARK: Wins

    func winsCard(_ screen: ObservatoryScreen) -> some View {
        let thisWeek = screen.wins?.first
        return Card {
            HStack {
                SectionTitle(text: "Wins")
                Spacer()
                Button("Add", systemImage: "plus") { addingWin = true }.font(Theme.Font.caption).tint(Theme.Palette.calmGlow)
            }
            if let thisWeek, !thisWeek.wins.isEmpty {
                Text("\(thisWeek.wins.count) this week").font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
                ForEach(thisWeek.wins.prefix(4)) { win in WinRow(win: win) }
            } else {
                Text("Your wins collect here: finished missions, money in, routines, habits kept up. Add your own too.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if (screen.wins ?? []).contains(where: { !$0.wins.isEmpty }) {
                Button("See every week") { showingWins = true }.font(Theme.Font.caption).tint(Theme.Palette.calmGlow)
            }
        }
    }

    func saveWin() {
        let title = newWin.trimmingCharacters(in: .whitespacesAndNewlines)
        newWin = ""
        guard !title.isEmpty else { return }
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        let win = WinRecord(kind: "own", ownId: AppModel.localId(), title: title, detail: "", day: Observatory.todayISO(), symbol: "star.fill")
        loader.update { screen in
            guard screen.wins?.isEmpty == false else { return }
            screen.wins?[0].wins.insert(win, at: 0)
        }
        Task { await app.addWin(title); await settle() }
    }

    func removeWin(_ id: Int) {
        loader.update { screen in
            guard let weeks = screen.wins else { return }
            for index in weeks.indices { screen.wins?[index].wins.removeAll { $0.kind == "own" && $0.ownId == id } }
        }
        guard id > 0 else { return }
        Task { await app.removeWin(id); await settle() }
    }

    // MARK: Wind-down

    func windDownCard(_ screen: ObservatoryScreen) -> some View {
        let state = screen.winddown ?? WindDownState()
        return Card {
            SectionTitle(text: "Wind-down")
            Toggle(isOn: Binding(get: { state.time != nil }, set: { on in setWindDown(on ? (state.time ?? "21:30") : "") })) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Screen-off reminder").font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                    Text("One nudge at the time you set. It counts toward the day's limit and never comes in quiet hours.")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            .tint(Theme.Palette.calm)
            if let time = state.time {
                DatePicker("At", selection: Binding(get: { Observatory.clockDate(time) }, set: { setWindDown(Observatory.clockText($0)) }),
                           displayedComponents: .hourAndMinute)
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
            }
            if let routine = state.routine {
                NavigationLink(value: HabitRoute.routine(routine.id)) {
                    Label("Start \(routine.title)", systemImage: "play.fill").frame(maxWidth: .infinity)
                }
                .buttonStyle(.bordered).tint(Theme.Palette.calmGlow)
            } else {
                Button("Set up a wind-down routine", systemImage: "list.bullet") {
                    Task { await app.setWindDown(time: nil, createRoutine: true); await settle() }
                }
                .buttonStyle(.bordered).tint(Theme.Palette.calmGlow)
            }
        }
    }

    private func setWindDown(_ time: String) {
        loader.update { screen in
            var state = screen.winddown ?? WindDownState()
            state.time = time.isEmpty ? nil : time
            screen.winddown = state
        }
        Task { await app.setWindDown(time: time); await settle() }
    }
}

extension Observatory {
    /// "21:30" as a date today, for the time picker.
    static func clockDate(_ text: String) -> Date {
        let parts = text.split(separator: ":").compactMap { Int($0) }
        let calendar = Calendar.melbourne
        return calendar.date(bySettingHour: parts.first ?? 21, minute: parts.count > 1 ? parts[1] : 30, second: 0, of: .now) ?? .now
    }

    static func clockText(_ date: Date) -> String {
        let parts = Calendar.melbourne.dateComponents([.hour, .minute], from: date)
        return String(format: "%02d:%02d", parts.hour ?? 21, parts.minute ?? 30)
    }

    static func levelColour(_ level: String) -> Color {
        switch level {
        case "heavy": Theme.Palette.loadHeavy
        case "normal": Theme.Palette.loadNormal
        case "rest": Theme.Palette.calmGlow
        default: Theme.Palette.loadLight
        }
    }
}

/// One day of the week as a bar: taller and warmer the heavier it is.
struct LoadBar: View {
    let day: LoadDay

    private var fraction: CGFloat {
        switch day.level {
        case "heavy": 1
        case "normal": 0.62
        case "rest": 0.3
        default: 0.34
        }
    }

    var body: some View {
        VStack(spacing: Theme.Space.xs) {
            GeometryReader { proxy in
                VStack {
                    Spacer(minLength: 0)
                    RoundedRectangle(cornerRadius: 6, style: .continuous)
                        .fill(Observatory.levelColour(day.level))
                        .frame(height: max(10, proxy.size.height * fraction))
                        .overlay(alignment: .top) {
                            if day.level == "rest" || !day.rest.isEmpty {
                                Image(systemName: "moon.fill").font(.caption2).foregroundStyle(Theme.Palette.background).padding(.top, 4)
                            }
                        }
                }
            }
            Text(day.weekday).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textSecondary)
            Text(Observatory.levelWords[day.level] ?? "").font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textFaint)
        }
        .frame(maxWidth: .infinity)
        .contentShape(Rectangle())
    }
}

struct LogEntryRow: View {
    let entry: LogEntryRecord

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(Observatory.dayName(entry.day)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            Text(entry.text).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct WinRow: View {
    let win: WinRecord

    var body: some View {
        HStack(spacing: Theme.Space.s) {
            Image(systemName: win.symbol).foregroundStyle(Theme.Palette.accent).frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(win.title).font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary).lineLimit(2)
                if !win.detail.isEmpty {
                    Text(win.detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            Spacer()
            Text(Observatory.dayDate(win.day)?.formatted(.dateTime.weekday(.abbreviated)) ?? "")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }
}

/// Every log entry, newest first. Swipe to remove (it's kept on the ship, just hidden).
struct CaptainsLogSheet: View {
    @Environment(\.dismiss) private var dismiss
    let entries: [LogEntryRecord]
    var remove: (Int) -> Void

    var body: some View {
        NavigationStack {
            List {
                ForEach(entries) { entry in
                    LogEntryRow(entry: entry)
                        .listRowBackground(Theme.Palette.surface)
                        .swipeActions { Button("Remove", role: .destructive) { remove(entry.id) } }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Captain's log")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
    }
}

/// The wins log by week, for the days it feels like nothing is getting done. Your own wins can be removed.
struct WinsSheet: View {
    @Environment(\.dismiss) private var dismiss
    let weeks: [WinWeek]
    var remove: (Int) -> Void

    var body: some View {
        NavigationStack {
            List {
                ForEach(weeks.filter { !$0.wins.isEmpty }) { week in
                    Section("\(week.label) · \(week.wins.count)") {
                        ForEach(week.wins) { win in
                            WinRow(win: win)
                                .listRowBackground(Theme.Palette.surface)
                                .swipeActions {
                                    if win.kind == "own", let id = win.ownId {
                                        Button("Remove", role: .destructive) { remove(id) }
                                    }
                                }
                        }
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Wins")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
    }
}
