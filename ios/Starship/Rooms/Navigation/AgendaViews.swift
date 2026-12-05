import SwiftUI

// MARK: Day

/// One day on a timeline: the parts of the day shaded behind, events solid, suggested blocks faded and dashed.
struct DayTimeline: View {
    let day: AgendaDay
    var choose: (GhostBlock) -> Void

    private let hourHeight: CGFloat = 54
    private let gutter: CGFloat = 52

    private var dayStart: Date { NavCalendar.date(day.date) ?? NavCalendar.calendar.startOfDay(for: .now) }

    private var firstHour: Int {
        let earliest = (day.timedEvents.map(\.startAt) + day.blocks.map(\.startAt))
            .map { NavCalendar.calendar.component(.hour, from: max($0, dayStart)) }.min() ?? 7
        return max(0, min(6, earliest))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            HStack {
                Text(day.dayType.label).font(Theme.Font.bodyStrong)
                if let reason = day.dayType.reason, !reason.isEmpty {
                    Text(reason).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
                }
            }
            ForEach(day.allDayEvents) { event in
                NavigationLink(value: EventRoute.value(for: event.id)) {
                    Label(event.title, systemImage: "sun.max")
                        .font(Theme.Font.caption)
                        .padding(.horizontal, 10).padding(.vertical, 6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(TrackColour.of(event.track).opacity(0.22), in: RoundedRectangle(cornerRadius: Theme.Radius.chip))
                }
                .buttonStyle(.plain)
            }
            GeometryReader { proxy in
                let width = proxy.size.width - gutter
                ZStack(alignment: .topLeading) {
                    shading(width: width)
                    hourLines
                    ForEach(layout) { item in
                        itemView(item, roomy: height(item.start, item.end) >= 64)
                            .frame(width: max(20, width / CGFloat(item.columns) - 4), height: max(26, height(item.start, item.end)))
                            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
                            .offset(x: gutter + width / CGFloat(item.columns) * CGFloat(item.column), y: y(item.start))
                    }
                    nowLine(width: width)
                }
            }
            .frame(height: CGFloat(24 - firstHour) * hourHeight)
        }
        .foregroundStyle(Theme.Palette.textPrimary)
    }

    // Shaded parts of the day (work, commute, evening…), with a small label in the gutter.
    private func shading(width: CGFloat) -> some View {
        ForEach(day.segments, id: \.self) { segment in
            let top = y(segment.start), bottom = y(segment.end)
            if bottom > top {
                // The label sits in the gutter, just under the hour, so it never covers an event.
                ZStack(alignment: .topLeading) {
                    Rectangle().fill(Self.shade(segment.key))
                    if bottom - top >= 30 {
                        Text(segment.label).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textFaint)
                            .lineLimit(1).minimumScaleFactor(0.7)
                            .frame(width: gutter - 8, alignment: .trailing)
                            .padding(.top, 9)
                    }
                }
                .frame(width: gutter + width, height: bottom - top)
                .offset(y: top)
            }
        }
    }

    private var hourLines: some View {
        ForEach(firstHour...23, id: \.self) { hour in
            HStack(spacing: 6) {
                Text(Self.hourLabel(hour)).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textFaint)
                    .frame(width: gutter - 8, alignment: .trailing)
                Rectangle().fill(Theme.Palette.track).frame(height: 1)
            }
            .offset(y: CGFloat(hour - firstHour) * hourHeight - 6)
        }
    }

    @ViewBuilder private func nowLine(width: CGFloat) -> some View {
        let now = Date.now
        if NavCalendar.key(now) == day.date, NavCalendar.calendar.component(.hour, from: now) >= firstHour {
            Rectangle().fill(Theme.Palette.badge).frame(width: width, height: 2)
                .offset(x: gutter, y: y(now))
                .accessibilityHidden(true)
        }
    }

    @ViewBuilder private func itemView(_ item: TimelineItem, roomy: Bool) -> some View {
        switch item.kind {
        case .event(let event):
            NavigationLink(value: EventRoute.value(for: event.id)) {
                tile(title: event.title, detail: NavCalendar.span(event.startAt, event.endAt), track: event.track, ghost: false,
                     important: event.important, roomy: roomy)
            }
            .buttonStyle(.plain)
        case .ghost(let block):
            Button { choose(block) } label: {
                tile(title: block.title, detail: "Suggested · " + NavCalendar.span(block.startAt, block.endAt), track: block.track,
                     ghost: true, important: false, roomy: roomy)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Suggested: \(block.title), \(NavCalendar.span(block.startAt, block.endAt))")
        }
    }

    private func tile(title: String, detail: String, track: String, ghost: Bool, important: Bool, roomy: Bool) -> some View {
        let colour = TrackColour.of(track)
        return VStack(alignment: .leading, spacing: 1) {
            HStack(spacing: 4) {
                if important { Image(systemName: "star.fill").font(.system(size: 9)) }
                Text(title).font(Theme.Font.caption).lineLimit(roomy ? 2 : 1)
            }
            Text(detail).font(Theme.Font.displayLabel).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
        }
        .padding(.horizontal, 6).padding(.vertical, 4)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(colour.opacity(ghost ? 0.10 : 0.30), in: RoundedRectangle(cornerRadius: 8, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 8, style: .continuous)
                .strokeBorder(colour.opacity(ghost ? 0.8 : 0.55), style: StrokeStyle(lineWidth: ghost ? 1.5 : 1, dash: ghost ? [5, 4] : []))
        }
        .opacity(ghost ? 0.85 : 1)
        .contentShape(Rectangle())
    }

    // MARK: Geometry

    private func y(_ date: Date) -> CGFloat {
        let minutes = date.timeIntervalSince(dayStart) / 60 - Double(firstHour * 60)
        return CGFloat(max(0, min(Double(24 - firstHour) * 60, minutes))) / 60 * hourHeight
    }

    private func height(_ start: Date, _ end: Date) -> CGFloat { y(end) - y(start) }

    private var layout: [TimelineItem] {
        let items = day.timedEvents.map { TimelineItem(kind: .event($0), start: $0.startAt, end: $0.endAt) }
            + day.blocks.map { TimelineItem(kind: .ghost($0), start: $0.startAt, end: $0.endAt) }
        return TimelineItem.arrange(items)
    }

    static func hourLabel(_ hour: Int) -> String {
        switch hour {
        case 0: "12 am"
        case 12: "noon"
        case 13...: "\(hour - 12) pm"
        default: "\(hour) am"
        }
    }

    static func shade(_ segment: String) -> Color {
        switch segment {
        case "work": Theme.Palette.trackDayJob.opacity(0.08)
        case "commute", "lunch": Theme.Palette.textFaint.opacity(0.08)
        case "after_work", "evening", "day": Theme.Palette.trackCreative.opacity(0.05)
        case "sleep", "wind_down": Theme.Palette.roomShadow.opacity(0.25)
        default: Color.clear
        }
    }
}

/// Something on the timeline, placed side by side with whatever it overlaps.
struct TimelineItem: Identifiable {
    enum Kind { case event(AgendaEvent), ghost(GhostBlock) }
    let kind: Kind
    let start: Date
    let end: Date
    var column = 0
    var columns = 1

    var id: String {
        switch kind {
        case .event(let event): "e\(event.id)"
        case .ghost(let block): "g\(block.id)"
        }
    }

    /// Overlapping items share the width: each cluster gets as many columns as it needs at its busiest.
    static func arrange(_ items: [TimelineItem]) -> [TimelineItem] {
        let sorted = items.sorted { ($0.start, $0.end) < ($1.start, $1.end) }
        var result: [TimelineItem] = []
        var cluster: [TimelineItem] = []
        var clusterEnd = Date.distantPast
        var columnEnds: [Date] = []

        func close() {
            let count = max(1, columnEnds.count)
            result += cluster.map { var item = $0; item.columns = count; return item }
            cluster.removeAll()
            columnEnds.removeAll()
        }

        for var item in sorted {
            if item.start >= clusterEnd { close() }
            if let free = columnEnds.firstIndex(where: { $0 <= item.start }) {
                item.column = free
                columnEnds[free] = item.end
            } else {
                item.column = columnEnds.count
                columnEnds.append(item.end)
            }
            clusterEnd = max(clusterEnd, item.end)
            cluster.append(item)
        }
        close()
        return result
    }
}

// MARK: Week

struct WeekList: View {
    let days: [AgendaDay]
    var openDay: (Date) -> Void
    var choose: (GhostBlock) -> Void
    var answer: (GhostBlock, Bool) -> Void

    var body: some View {
        ForEach(days) { day in
            Card {
                Button { if let date = NavCalendar.date(day.date) { openDay(date) } } label: {
                    HStack {
                        Text(NavCalendar.date(day.date).map { NavCalendar.format($0, "EEE d") } ?? day.date)
                            .font(Theme.Font.heading)
                        Text(day.dayType.label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Open \(day.date)")
                if day.events.isEmpty && day.blocks.isEmpty {
                    Text("Nothing booked.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
                ForEach(day.events) { event in
                    NavigationLink(value: EventRoute.value(for: event.id)) {
                        row(time: event.allDay ? "All day" : NavCalendar.time(event.startAt), title: event.title, track: event.track,
                            ghost: false, important: event.important)
                    }
                    .buttonStyle(.plain)
                }
                ForEach(day.blocks) { block in
                    HStack(spacing: Theme.Space.s) {
                        Button { choose(block) } label: {
                            row(time: NavCalendar.time(block.startAt), title: block.title, track: block.track, ghost: true, important: false)
                        }
                        .buttonStyle(.plain)
                        Button { answer(block, true) } label: { Image(systemName: "checkmark.circle.fill").font(.system(size: 22)) }
                            .buttonStyle(.plain).foregroundStyle(Theme.Palette.success)
                            .accessibilityLabel("Accept \(block.title)")
                        Button { answer(block, false) } label: { Image(systemName: "xmark.circle").font(.system(size: 22)) }
                            .buttonStyle(.plain).foregroundStyle(Theme.Palette.textSecondary)
                            .accessibilityLabel("Skip \(block.title)")
                    }
                }
            }
        }
    }

    private func row(time: String, title: String, track: String, ghost: Bool, important: Bool) -> some View {
        HStack(spacing: Theme.Space.s) {
            Text(time).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).frame(width: 64, alignment: .leading)
            Capsule()
                .strokeBorder(TrackColour.of(track), style: StrokeStyle(lineWidth: 1.5, dash: ghost ? [3, 2] : []))
                .background(Capsule().fill(TrackColour.of(track).opacity(ghost ? 0 : 1)))
                .frame(width: 4, height: 18)
            if important { Image(systemName: "star.fill").font(.system(size: 10)).foregroundStyle(Theme.Palette.accent) }
            Text(title).font(Theme.Font.body).lineLimit(2)
                .foregroundStyle(ghost ? Theme.Palette.textSecondary : Theme.Palette.textPrimary)
                .italic(ghost)
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }
}

// MARK: Month

struct MonthGrid: View {
    let days: [AgendaDay]
    let month: Int
    var openDay: (Date) -> Void

    private let columns = Array(repeating: GridItem(.flexible(), spacing: 4), count: 7)

    var body: some View {
        Card {
            LazyVGrid(columns: columns, spacing: 4) {
                ForEach(["M", "T", "W", "T", "F", "S", "S"].indices, id: \.self) { index in
                    Text(["M", "T", "W", "T", "F", "S", "S"][index]).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
                ForEach(days) { day in
                    let date = NavCalendar.date(day.date) ?? .now
                    Button { openDay(date) } label: { cell(day, date: date) }
                        .buttonStyle(.plain)
                        .accessibilityLabel("\(NavCalendar.format(date, "EEEE d MMMM")), \(day.events.count) events, \(day.blocks.count) suggested")
                }
            }
        }
    }

    private func cell(_ day: AgendaDay, date: Date) -> some View {
        let inMonth = NavCalendar.month(of: date) == month
        let today = NavCalendar.key(.now) == day.date
        let off = ["day_off", "family", "sick"].contains(day.dayType.key)
        return VStack(spacing: 3) {
            Text("\(NavCalendar.calendar.component(.day, from: date))")
                .font(Theme.Font.bodyStrong)
                .foregroundStyle(today ? Theme.Palette.background : (inMonth ? Theme.Palette.textPrimary : Theme.Palette.textFaint))
                .frame(width: 30, height: 30)
                .background(Circle().fill(today ? Theme.Palette.accent : Color.clear))
            HStack(spacing: 2) {
                ForEach(Array(Set(day.events.map(\.track))).sorted().prefix(3), id: \.self) { track in
                    Circle().fill(TrackColour.of(track)).frame(width: 5, height: 5)
                }
                if !day.blocks.isEmpty {
                    Circle().strokeBorder(Theme.Palette.trackCreative, lineWidth: 1).frame(width: 6, height: 6)
                }
            }
            .frame(height: 6)
        }
        .frame(maxWidth: .infinity, minHeight: 48)
        .background(off && inMonth ? Theme.Palette.trackLife.opacity(0.08) : Color.clear,
                    in: RoundedRectangle(cornerRadius: 8, style: .continuous))
        .opacity(inMonth ? 1 : 0.55)
    }
}

// MARK: Ghost sheet

/// What a suggested block is for, with accept, move and skip.
struct GhostSheet: View {
    let block: GhostBlock
    var answer: (Bool) -> Void
    var move: (Date) -> Void
    @State private var moving = false
    @State private var newStart: Date

    init(block: GhostBlock, answer: @escaping (Bool) -> Void, move: @escaping (Date) -> Void) {
        self.block = block
        self.answer = answer
        self.move = move
        _newStart = State(initialValue: block.startAt)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            Label("Suggested block", systemImage: "sparkles").font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            Text(block.title).font(Theme.Font.title)
            Text("\(NavCalendar.format(block.startAt, "EEE d MMM")) · \(NavCalendar.span(block.startAt, block.endAt))")
                .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            if let reason = block.reason, !reason.isEmpty {
                Text(reason).font(Theme.Font.body)
            }
            if let by = block.createdBy, !by.isEmpty {
                Text("Suggested by \(by)").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            if moving {
                DatePicker("New start", selection: $newStart, displayedComponents: [.date, .hourAndMinute])
                    .environment(\.timeZone, NavCalendar.zone)
                    .tint(Theme.Palette.accent)
                Button { move(newStart) } label: { wide("Move here", prominent: true) }.buttonStyle(.plain)
            } else {
                Button { answer(true) } label: { wide("Accept · add to calendar", prominent: true) }.buttonStyle(.plain)
                HStack(spacing: Theme.Space.s) {
                    Button { withAnimation(.snappy) { moving = true } } label: { wide("Move", prominent: false) }.buttonStyle(.plain)
                    Button { answer(false) } label: { wide("Skip", prominent: false) }.buttonStyle(.plain)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(Theme.Space.l)
        .foregroundStyle(Theme.Palette.textPrimary)
        .presentationBackground(Theme.Palette.surface)
    }

    private func wide(_ title: String, prominent: Bool) -> some View {
        Text(title)
            .font(Theme.Font.bodyStrong)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 12)
            .foregroundStyle(prominent ? Theme.Palette.background : Theme.Palette.textPrimary)
            .background(prominent ? Theme.Palette.accent : Theme.Palette.surfaceRaised, in: Capsule())
    }
}
