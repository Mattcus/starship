import SwiftUI

/// The Navigation room: the calendar by day, week or month, with suggested work blocks shown faded.
struct NavigationRoomView: View {
    @Environment(AppModel.self) private var app
    @State private var mode: AgendaMode = .week
    @State private var anchor = Date.now
    @State private var planning = false
    @State private var planNote: String?
    @State private var reloads = 0

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                Picker("View", selection: $mode) {
                    ForEach(AgendaMode.allCases) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                dateBar
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                AgendaScreen(mode: mode, start: mode.start(for: anchor), reloads: reloads,
                             openDay: { date in withAnimation(.snappy) { anchor = date; mode = .day } },
                             suggest: suggest, planning: planning, planNote: planNote)
                    .id("\(mode.rawValue)-\(NavCalendar.key(mode.start(for: anchor)))")
            }
            .padding(Theme.Space.m)
        }
        .navigationTitle("Navigation")
        .toolbarTitleDisplayMode(.large)
    }

    private var dateBar: some View {
        HStack(spacing: Theme.Space.s) {
            Button { step(-1) } label: { Image(systemName: "chevron.left").frame(width: 36, height: 36) }
                .accessibilityLabel("Earlier")
            Text(mode.title(for: anchor)).font(Theme.Font.heading).frame(maxWidth: .infinity)
            Button { step(1) } label: { Image(systemName: "chevron.right").frame(width: 36, height: 36) }
                .accessibilityLabel("Later")
            Button("Today") { withAnimation(.snappy) { anchor = .now } }
                .font(Theme.Font.caption)
                .padding(.horizontal, 10).padding(.vertical, 6)
                .background(Theme.Palette.surface, in: Capsule())
        }
        .buttonStyle(.plain)
        .foregroundStyle(Theme.Palette.textPrimary)
    }

    private func step(_ direction: Int) {
        withAnimation(.snappy) { anchor = mode.step(anchor, by: direction) }
    }

    private func suggest() {
        planning = true
        Task {
            defer { planning = false }
            do {
                let result = try await app.suggestBlocks()
                planNote = result.created == 0
                    ? "No new blocks: the week is already planned or there's no free time left."
                    : "Suggested \(result.created) block\(result.created == 1 ? "" : "s") for this week."
                reloads += 1
            } catch let error as APIError {
                planNote = error.message
            } catch {
                planNote = APIError.badResponse.message
            }
        }
    }
}

/// One loaded run of days. Rebuilt (with its own cache entry) whenever the view or the date changes.
private struct AgendaScreen: View {
    @Environment(AppModel.self) private var app
    let mode: AgendaMode
    let start: Date
    let reloads: Int
    var openDay: (Date) -> Void
    var suggest: () -> Void
    let planning: Bool
    let planNote: String?
    @State private var loader: ScreenLoader<AgendaResponse>
    @State private var chosen: GhostBlock?

    init(mode: AgendaMode, start: Date, reloads: Int, openDay: @escaping (Date) -> Void, suggest: @escaping () -> Void,
         planning: Bool, planNote: String?) {
        self.mode = mode
        self.start = start
        self.reloads = reloads
        self.openDay = openDay
        self.suggest = suggest
        self.planning = planning
        self.planNote = planNote
        let key = NavCalendar.key(start)
        _loader = State(initialValue: ScreenLoader(key: "nav.\(mode.rawValue).\(key)",
                                                   path: "api/v2/navigation?start=\(key)&days=\(mode.days)"))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            if let agenda = loader.value {
                GhostSummary(waiting: agenda.ghostsWaiting, planning: planning, note: planNote, suggest: suggest)
                switch mode {
                case .day:
                    if let day = agenda.days.first { DayTimeline(day: day, choose: { chosen = $0 }) }
                case .week:
                    WeekList(days: agenda.days, openDay: openDay, choose: { chosen = $0 }, answer: answer)
                case .month:
                    MonthGrid(days: agenda.days, month: NavCalendar.month(of: start.addingTimeInterval(8 * 86_400)), openDay: openDay)
                }
            } else if let message = loader.errorMessage {
                Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
            } else {
                ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity, minHeight: 200)
            }
            UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
        }
        .task { await loader.load(using: app) }
        .onChange(of: reloads) { Task { await loader.refresh(using: app) } }
        .refreshable { await loader.refresh(using: app) }
        .sheet(item: $chosen) { block in
            GhostSheet(block: block, answer: { accept in answer(block, accept) }, move: { start in move(block, to: start) })
                .presentationDetents([.medium, .large])
        }
    }

    /// Every change shows at once, is sent (or queued if offline), then the calendar reloads.
    private func answer(_ block: GhostBlock, _ accept: Bool) {
        chosen = nil
        withAnimation(.snappy) {
            loader.update { agenda in
                for index in agenda.days.indices { agenda.days[index].blocks.removeAll { $0.id == block.id } }
                agenda.ghostsWaiting = max(0, agenda.ghostsWaiting - 1)
            }
        }
        Task { await app.answerBlock(block.id, accept: accept); await afterWrite() }
    }

    private func move(_ block: GhostBlock, to start: Date) {
        chosen = nil
        let length = block.endAt.timeIntervalSince(block.startAt)
        withAnimation(.snappy) {
            loader.update { agenda in
                for index in agenda.days.indices { agenda.days[index].blocks.removeAll { $0.id == block.id } }
                var moved = block
                moved.startAt = start
                moved.endAt = start.addingTimeInterval(length)
                if let index = agenda.days.firstIndex(where: { $0.date == NavCalendar.key(start) }) {
                    agenda.days[index].blocks.append(moved)
                    agenda.days[index].blocks.sort { $0.startAt < $1.startAt }
                }
            }
        }
        Task { await app.moveBlock(block.id, to: start); await afterWrite() }
    }

    private func afterWrite() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }
}

// MARK: Mode and dates

enum AgendaMode: String, CaseIterable, Identifiable {
    case day, week, month
    var id: String { rawValue }
    var title: String { rawValue.capitalized }
    var days: Int { switch self { case .day: 1; case .week: 7; case .month: 42 } }

    func start(for anchor: Date) -> Date {
        switch self {
        case .day: NavCalendar.calendar.startOfDay(for: anchor)
        case .week: NavCalendar.calendar.startOfDay(for: anchor)  // the next seven days, so a Sunday isn't all behind him
        case .month: NavCalendar.monday(onOrBefore: NavCalendar.firstOfMonth(anchor))
        }
    }

    func step(_ anchor: Date, by direction: Int) -> Date {
        let calendar = NavCalendar.calendar
        switch self {
        case .day: return calendar.date(byAdding: .day, value: direction, to: anchor) ?? anchor
        case .week: return calendar.date(byAdding: .day, value: 7 * direction, to: anchor) ?? anchor
        case .month: return calendar.date(byAdding: .month, value: direction, to: anchor) ?? anchor
        }
    }

    func title(for anchor: Date) -> String {
        switch self {
        case .day: return NavCalendar.format(anchor, "EEE d MMM")
        case .week:
            let first = NavCalendar.calendar.startOfDay(for: anchor)
            let last = NavCalendar.calendar.date(byAdding: .day, value: 6, to: first) ?? first
            return "\(NavCalendar.format(first, "d MMM")) – \(NavCalendar.format(last, "d MMM"))"
        case .month: return NavCalendar.format(anchor, "MMMM yyyy")
        }
    }
}

/// Dates in Marcus's time zone, whatever the phone is set to.
enum NavCalendar {
    static let zone = TimeZone(identifier: "Australia/Melbourne") ?? .current
    static let calendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        calendar.firstWeekday = 2
        return calendar
    }()

    static func format(_ date: Date, _ pattern: String) -> String {
        let formatter = DateFormatter()
        formatter.calendar = calendar
        formatter.timeZone = zone
        formatter.locale = Locale(identifier: "en_AU")
        formatter.dateFormat = pattern
        return formatter.string(from: date)
    }

    static func key(_ date: Date) -> String { format(date, "yyyy-MM-dd") }

    static func date(_ key: String) -> Date? {
        let formatter = DateFormatter()
        formatter.calendar = calendar
        formatter.timeZone = zone
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter.date(from: key)
    }

    static func monday(onOrBefore date: Date) -> Date {
        let day = calendar.startOfDay(for: date)
        let weekday = calendar.component(.weekday, from: day)  // 1 = Sunday
        return calendar.date(byAdding: .day, value: -((weekday + 5) % 7), to: day) ?? day
    }

    static func firstOfMonth(_ date: Date) -> Date {
        calendar.date(from: calendar.dateComponents([.year, .month], from: date)) ?? date
    }

    static func month(of date: Date) -> Int { calendar.component(.month, from: date) }

    static func time(_ date: Date) -> String { format(date, "h:mm a").lowercased() }

    static func span(_ start: Date, _ end: Date) -> String { "\(time(start)) – \(time(end))" }
}

// MARK: Small pieces

struct RefusalCard: View {
    let text: String
    var dismiss: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Theme.Palette.warning)
            Text(text).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textPrimary)
            Spacer(minLength: 0)
            Button(action: dismiss) { Image(systemName: "xmark").font(Theme.Font.caption) }
                .buttonStyle(.plain).foregroundStyle(Theme.Palette.textSecondary)
                .accessibilityLabel("Dismiss")
        }
        .padding(Theme.Space.m)
        .background(Theme.Palette.warning.opacity(0.15), in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
    }
}

private struct GhostSummary: View {
    let waiting: Int
    let planning: Bool
    let note: String?
    var suggest: () -> Void

    var body: some View {
        Card {
            HStack(spacing: Theme.Space.s) {
                Image(systemName: "sparkles.rectangle.stack").foregroundStyle(Theme.Palette.accent)
                Text(waiting == 0 ? "No suggested blocks waiting" : "\(waiting) suggested block\(waiting == 1 ? "" : "s") waiting")
                    .font(Theme.Font.bodyStrong)
                Spacer(minLength: 0)
                Button(action: suggest) {
                    if planning { ProgressView().tint(Theme.Palette.background) } else { Text("Suggest") }
                }
                .font(Theme.Font.caption)
                .padding(.horizontal, 12).padding(.vertical, 6)
                .foregroundStyle(Theme.Palette.background)
                .background(Theme.Palette.accent, in: Capsule())
                .buttonStyle(.plain)
                .disabled(planning)
                .accessibilityLabel("Suggest work blocks for this week")
            }
            if let note { Text(note).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
        }
    }
}

enum TrackColour {
    static func of(_ track: String) -> Color {
        switch track {
        case "day_job": Theme.Palette.trackDayJob
        case "creative": Theme.Palette.trackCreative
        default: Theme.Palette.trackLife
        }
    }
}
