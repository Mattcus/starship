import SwiftUI

// MARK: Quick capture

/// A text field at the top of the Bridge. Anything typed lands in the inbox, even on the train with no signal.
struct QuickCaptureBar: View {
    @Environment(AppModel.self) private var app
    var onCaptured: () -> Void = {}
    @State private var text = ""
    @FocusState private var focused: Bool

    var body: some View {
        HStack(spacing: Theme.Space.s) {
            Image(systemName: "tray.and.arrow.down.fill").foregroundStyle(Theme.Palette.accent)
            TextField("Capture anything…", text: $text, axis: .vertical)
                .lineLimit(1...4)
                .focused($focused)
                .submitLabel(.send)
                .onSubmit(send)
                .foregroundStyle(Theme.Palette.textPrimary)
            if !text.isEmpty {
                Button(action: send) {
                    Image(systemName: "arrow.up.circle.fill").font(.system(size: 26)).foregroundStyle(Theme.Palette.accent)
                }
                .accessibilityLabel("Save to inbox")
            }
        }
        .font(Theme.Font.body)
        .padding(.horizontal, Theme.Space.m).padding(.vertical, 12)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
        .background(Theme.Palette.surface.opacity(0.55), in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
    }

    private func send() {
        let saved = text
        guard !saved.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        text = ""
        Task {
            await app.capture(saved)
            onCaptured()
        }
    }
}

// MARK: Top three

struct TopThreeCard: View {
    let items: [TopItem]
    var answer: (TopItem, String) -> Void
    @State private var explaining: String?  // the one whose "why" is open

    var body: some View {
        Card {
            SectionTitle(text: "Top three")
            if items.isEmpty {
                Text("Nothing needs you right now.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(Array(items.enumerated()), id: \.element.key) { index, item in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                HStack(alignment: .top, spacing: Theme.Space.s) {
                    Image(systemName: Self.symbol(for: item.kind))
                        .font(.system(size: 18, weight: .semibold))
                        .foregroundStyle(Self.colour(for: item.track))
                        .frame(width: 26)
                    VStack(alignment: .leading, spacing: 2) {
                        if let opportunity = item.opportunityId {
                            NavigationLink(value: OpportunityRoute.value(opportunity)) {
                                Text(item.title).font(Theme.Font.bodyStrong).fixedSize(horizontal: false, vertical: true)
                                    .multilineTextAlignment(.leading)
                            }
                            .buttonStyle(.plain)
                        } else if item.invoiceId != nil || item.kind == "admin" {
                            NavigationLink(value: item.kind == "admin" ? "quarters" : "vault") {
                                Text(item.title).font(Theme.Font.bodyStrong).fixedSize(horizontal: false, vertical: true)
                                    .multilineTextAlignment(.leading)
                            }
                            .buttonStyle(.plain)
                        } else {
                            Text(item.title).font(Theme.Font.bodyStrong).fixedSize(horizontal: false, vertical: true)
                        }
                        if let detail = item.detail, !detail.isEmpty {
                            Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(3)
                        }
                        if explaining == item.key, let why = item.why, !why.isEmpty {
                            // Warnings stay: they can be put off, never quietened.
                            WhyLine(text: why, notRelevant: item.kind == "warning" ? nil : { answer(item, "not_relevant") })
                                .transition(.opacity.combined(with: .move(edge: .top)))
                        }
                        HStack(spacing: Theme.Space.s) {
                            if item.kind != "warning" {
                                answerButton(item.kind == "follow_up" ? "Followed up" : item.kind == "chase" ? "Chased" : "Done", "checkmark", item, "done", prominent: true)
                            }
                            answerButton("Later", "clock", item, "later")
                            answerButton("Skip", "xmark", item, "skip")
                            Spacer(minLength: 0)
                            if item.why?.isEmpty == false {
                                Button {
                                    withAnimation(.snappy) { explaining = explaining == item.key ? nil : item.key }
                                } label: {
                                    Image(systemName: explaining == item.key ? "info.circle.fill" : "info.circle")
                                        .font(Theme.Font.body).foregroundStyle(Theme.Palette.textFaint)
                                        .frame(minWidth: 44, minHeight: 32)
                                }
                                .buttonStyle(.plain)
                                .accessibilityLabel("Why am I seeing this?")
                            }
                        }
                        .padding(.top, Theme.Space.xs)
                    }
                    .contextMenu {
                        if let why = item.why, !why.isEmpty {
                            Button("Why am I seeing this?", systemImage: "info.circle") { withAnimation(.snappy) { explaining = item.key } }
                        }
                        if item.kind != "warning" {
                            Button("Not relevant", systemImage: "hand.thumbsdown") { answer(item, "not_relevant") }
                        }
                    }
                }
            }
        }
    }

    private func answerButton(_ title: String, _ symbol: String, _ item: TopItem, _ response: String, prominent: Bool = false) -> some View {
        Button { answer(item, response) } label: {
            Label(title, systemImage: symbol)
                .font(Theme.Font.caption)
                .padding(.horizontal, 10).padding(.vertical, 6)
                .foregroundStyle(prominent ? Theme.Palette.background : Theme.Palette.textPrimary)
                .background(prominent ? Theme.Palette.accent : Theme.Palette.surface, in: Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("\(title): \(item.title)")
    }

    static func symbol(for kind: String) -> String {
        switch kind {
        case "mission": "flag.fill"
        case "day_job": "briefcase.fill"
        case "commitment": "hand.raised.fill"
        case "inbox": "tray.fill"
        case "warning": "exclamationmark.triangle.fill"
        case "follow_up": "arrow.uturn.forward"
        case "deadline": "calendar.badge.exclamationmark"
        case "scout": "binoculars.fill"
        case "chase": "envelope.badge.fill"
        case "outfit": "tshirt.fill"
        case "admin": "doc.text.fill"
        default: "sparkles"
        }
    }

    static func colour(for track: String) -> Color {
        switch track {
        case "day_job": Theme.Palette.trackDayJob
        case "creative": Theme.Palette.trackCreative
        default: Theme.Palette.trackLife
        }
    }
}

// MARK: Next event and up next

struct UpNextCard: View {
    let nextEvent: NextEvent?
    let items: [UpNextItem]

    var body: some View {
        Card {
            SectionTitle(text: "Up next")
            if let nextEvent {
                HStack(spacing: Theme.Space.s) {
                    Image(systemName: "calendar").foregroundStyle(Theme.Palette.trackDayJob).frame(width: 26)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(nextEvent.title).font(Theme.Font.bodyStrong)
                        if let when = nextEvent.when { Text(when).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
                    }
                }
            }
            ForEach(items) { item in
                NavigationLink(value: item.room ?? "studio") {
                    HStack(spacing: Theme.Space.s) {
                        Image(systemName: "flag").foregroundStyle(Theme.Palette.trackCreative).frame(width: 26)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(item.title).font(Theme.Font.body).lineLimit(2)
                            Text(item.quest).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        Spacer(minLength: 0)
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
    }
}

// MARK: Morning brief

/// Today's briefing: open in the morning, folded away after midday.
struct BriefCard: View {
    let brief: MorningBrief
    @State private var open: Bool

    init(brief: MorningBrief, now: Date = .now) {
        self.brief = brief
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Australia/Melbourne") ?? .current
        _open = State(initialValue: calendar.component(.hour, from: now) < 12)
    }

    var body: some View {
        Card {
            Button { withAnimation(.snappy) { open.toggle() } } label: {
                HStack {
                    SectionTitle(text: "Morning brief")
                    Spacer()
                    Image(systemName: "chevron.down").font(.system(size: 12, weight: .bold))
                        .foregroundStyle(Theme.Palette.textFaint).rotationEffect(.degrees(open ? 180 : 0))
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            if open {
                if !brief.summary.isEmpty { Text(brief.summary).font(Theme.Font.body) }
                ForEach(brief.eventsToday, id: \.self) { event in
                    HStack(spacing: Theme.Space.s) {
                        Text(event.startAt?.formatted(date: .omitted, time: .shortened) ?? "All day")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).frame(width: 70, alignment: .leading)
                        Text(event.title).font(Theme.Font.body)
                    }
                }
                ForEach(brief.crewNotes, id: \.self) { note in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(note.speaker).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                        Text(note.message).font(Theme.Font.body)
                    }
                }
            } else if !brief.summary.isEmpty {
                Text(brief.summary).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(1)
            }
        }
    }
}

// MARK: Inbox

struct InboxCard: View {
    @Environment(AppModel.self) private var app
    @State private var flagging: InboxEntry?
    let items: [InboxEntry]
    let openCount: Int
    let pending: [String]
    let projects: [ProjectRef]
    var tick: (InboxEntry) -> Void
    var move: (InboxEntry, String) -> Void
    var makeMission: (InboxEntry, ProjectRef) -> Void

    var body: some View {
        Card {
            HStack {
                SectionTitle(text: "Inbox")
                Spacer()
                if openCount > 0 { Badge(count: openCount) }
            }
            if items.isEmpty && pending.isEmpty {
                Text("Empty. Anything you capture lands here.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(pending, id: \.self) { text in
                HStack(spacing: Theme.Space.s) {
                    Image(systemName: "icloud.and.arrow.up").foregroundStyle(Theme.Palette.textFaint).frame(width: 26)
                    Text(text).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
                    Spacer(minLength: 0)
                }
                .accessibilityLabel("\(text), waiting to send")
            }
            ForEach(items) { item in
                HStack(alignment: .top, spacing: Theme.Space.s) {
                    Button { tick(item) } label: {
                        Image(systemName: "circle").font(.system(size: 20)).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    .buttonStyle(.plain)
                    .frame(width: 26)
                    .accessibilityLabel("Tick off \(item.text)")
                    VStack(alignment: .leading, spacing: 2) {
                        Text(item.text).font(Theme.Font.body).fixedSize(horizontal: false, vertical: true)
                        if !item.room.isEmpty {
                            Label(item.project.flatMap { $0.isEmpty ? nil : $0 } ?? RoomArt.name(for: item.room),
                                  systemImage: RoomArt.symbol(for: item.room))
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                        }
                    }
                    Spacer(minLength: 0)
                    Menu {
                        Menu("Move to room") {
                            ForEach(RoomArt.keys, id: \.self) { key in
                                Button { move(item, key) } label: { Label(RoomArt.name(for: key), systemImage: RoomArt.symbol(for: key)) }
                            }
                        }
                        if !projects.isEmpty {
                            Menu("Make it a mission in…") {
                                ForEach(projects) { project in
                                    Button(project.title) { makeMission(item, project) }
                                }
                            }
                        }
                        Button { flagging = item } label: { Label("Post-worthy", systemImage: "megaphone") }
                        Button { tick(item) } label: { Label("Done", systemImage: "checkmark") }
                    } label: {
                        Image(systemName: "ellipsis.circle").font(.system(size: 20)).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    .accessibilityLabel("Sort \(item.text)")
                }
            }
        }
        .sheet(item: $flagging) { item in
            IdeaSheet(start: NewIdea(title: item.text, origin: item.id > 0 ? "inbox:\(item.id)" : "typed")) { idea in
                Task { await app.addIdea(idea) }
            }
        }
    }
}

/// The one-line reason under a suggestion, with "Not relevant" to teach the Bridge.
struct WhyLine: View {
    let text: String
    var notRelevant: (() -> Void)?

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            Label(text, systemImage: "info.circle")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
            if let notRelevant {
                Button(action: notRelevant) {
                    Label("Not relevant", systemImage: "hand.thumbsdown").font(Theme.Font.caption)
                }
                .buttonStyle(.plain)
                .foregroundStyle(Theme.Palette.accent)
                .accessibilityHint("Hides it for a week. Three times on the same kind of day and these stop on that kind of day.")
            }
        }
        .padding(Theme.Space.s)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.Palette.surface.opacity(0.6), in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
    }
}
