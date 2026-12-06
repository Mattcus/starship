import SwiftUI

/// Comms: what to post and where to be seen. The content calendar, the ideas inbox, the channels Marcus set up,
/// and chances to be seen from the Shuttle. Opens from cache; every change works offline. The app never posts.
struct CommsRoomView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<CommsScreen>(key: "comms", path: "api/v2/comms")
    @AppStorage("comms.side") private var side = "all"
    @State private var adding = false
    @State private var planning: ContentPost?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let refusal = app.refusal { RefusalCard(text: refusal) { app.refusal = nil } }
                if let screen = loader.value {
                    content(screen)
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
        .navigationTitle("Comms")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            if let officer = loader.value?.officer {
                NavigationLink(value: ChatRoute.value(for: String(officer.id))) { Label("Chat with \(officer.name)", systemImage: "bubble.left.fill") }
            }
            NavigationLink(value: CommsRoute.channels) { Label("Channels", systemImage: "dot.radiowaves.left.and.right") }
            Button("New idea", systemImage: "plus") { adding = true }
        }
        .sheet(isPresented: $adding) {
            IdeaSheet(start: NewIdea(side: side == "business" ? "business" : "personal")) { idea in
                loader.update { $0 = $0.adding(idea, localId: AppModel.localId()) }
                Task { await app.addIdea(idea); await settle() }
            }
        }
        .sheet(item: $planning) { post in
            PlanSheet(post: post, channels: loader.value?.channels.filter { $0.status == "active" } ?? []) { plan in
                Task { await app.planPost(post.id, plan); await settle() }
            }
        }
        .task { await loader.load(using: app) }
        .onAppear { if loader.value != nil { Task { await loader.refresh(using: app) } } }  // back from a post or the channels
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    @ViewBuilder private func content(_ screen: CommsScreen) -> some View {
        Picker("Show", selection: $side) {
            Text("All").tag("all")
            Text("Personal").tag("personal")
            Text("Studios").tag("business")
        }
        .pickerStyle(.segmented)
        if let day = screen.contentDay { contentDay(day) }
        calendar(screen)
        ideas(screen)
        channels(screen)
        if !screen.excursions.isEmpty { excursions(screen.excursions) }
    }

    // MARK: Sections

    private func contentDay(_ day: ContentDay) -> some View {
        Card(tint: Theme.Palette.surfaceRaised) {
            Label("Content session offered", systemImage: "sparkles.rectangle.stack")
                .font(Theme.Font.heading).foregroundStyle(Theme.Palette.accent)
            Text("\(NavCalendar.format(day.startAt, "EEE d MMM, h:mm a")) to \(NavCalendar.format(day.endAt, "h:mm a"))")
                .font(Theme.Font.bodyStrong)
            Text(day.reason).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
            NavigationLink(value: "navigation") {
                Label("Approve, move or skip it in Navigation", systemImage: "calendar")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            }
            .buttonStyle(.plain)
        }
    }

    private func calendar(_ screen: CommsScreen) -> some View {
        let posts = Comms.filter(screen.calendar, side: side)
        return Card {
            SectionTitle(text: "Content calendar")
            if posts.isEmpty {
                Text("Nothing planned yet. Plan an idea for a channel and it shows here by date.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(Comms.grouped(posts, today: screen.today), id: \.title) { group in
                Text(group.title.uppercased()).font(Theme.Font.badge).foregroundStyle(Theme.Palette.textFaint)
                    .padding(.top, Theme.Space.xs)
                ForEach(group.posts) { post in
                    NavigationLink(value: CommsRoute.post(post.id)) { PostRow(post: post) }
                        .buttonStyle(.plain)
                        .disabled(post.id < 0)
                }
            }
        }
    }

    private func ideas(_ screen: CommsScreen) -> some View {
        let ideas = Comms.filter(screen.ideas, side: side)
        return Card {
            HStack {
                SectionTitle(text: "Ideas")
                Spacer()
                Button { adding = true } label: { Label("New idea", systemImage: "plus") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            if ideas.isEmpty {
                Text("Flag anything as post-worthy: a finished mission or project, something in your inbox, or type one here.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            }
            ForEach(Array(ideas.enumerated()), id: \.element.id) { index, idea in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                ideaRow(idea)
            }
        }
    }

    private func ideaRow(_ idea: ContentPost) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: "lightbulb").foregroundStyle(Theme.Palette.accent).frame(width: 22).padding(.top, 2)
            VStack(alignment: .leading, spacing: 2) {
                Text(idea.title).font(Theme.Font.bodyStrong).fixedSize(horizontal: false, vertical: true)
                if !idea.notes.isEmpty {
                    Text(idea.notes).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                }
                Text([Comms.side(idea.side), CommsWords.origin(idea.origin)].compactMap { $0 }.joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
            Spacer(minLength: 0)
            Button("Plan") { planning = idea }
                .font(Theme.Font.caption.weight(.semibold))
                .buttonStyle(.borderedProminent).buttonBorderShape(.capsule).tint(Theme.Palette.accent)
                .foregroundStyle(Theme.Palette.background)
                .disabled(idea.id < 0)
            Menu {
                NavigationLink(value: CommsRoute.post(idea.id)) { Label("Open", systemImage: "square.and.pencil") }
                Button("Not worth it", systemImage: "xmark", role: .destructive) { dismiss(idea) }
            } label: {
                Image(systemName: "ellipsis").foregroundStyle(Theme.Palette.textSecondary).frame(width: 28, height: 30)
            }
            .disabled(idea.id < 0)
        }
    }

    private func dismiss(_ idea: ContentPost) {
        let edit = PostEdit(status: "dismissed")
        withAnimation(.snappy) { loader.update { $0.apply(edit, to: idea.id) } }
        Task { await app.editPost(idea.id, edit); await settle() }
    }

    private func channels(_ screen: CommsScreen) -> some View {
        let shown = side == "all" ? screen.channels : screen.channels.filter { $0.side == side }
        return Card {
            HStack {
                SectionTitle(text: "Channels")
                Spacer()
                NavigationLink(value: CommsRoute.channels) { Text("Change") }
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent).buttonStyle(.plain)
            }
            if shown.isEmpty {
                Text("No channels here. Add one from Change.").font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(shown) { channel in
                HStack(spacing: Theme.Space.s) {
                    Image(systemName: Comms.kindSymbol(channel.kind)).foregroundStyle(Theme.Palette.accent).frame(width: 22)
                    VStack(alignment: .leading, spacing: 1) {
                        Text(channel.name).font(Theme.Font.bodyStrong)
                        Text(Comms.side(channel.side)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    }
                    Spacer()
                    Text(Comms.pace(channel)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
                .opacity(channel.status == "paused" ? 0.5 : 1)
            }
        }
    }

    private func excursions(_ rows: [Excursion]) -> some View {
        Card {
            SectionTitle(text: "Be seen")
            ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                if index > 0 { Divider().overlay(Theme.Palette.textFaint) }
                NavigationLink(value: OpportunityRoute.value(row.id)) {
                    HStack(alignment: .top, spacing: Theme.Space.s) {
                        Image(systemName: "person.wave.2.fill").foregroundStyle(Theme.Palette.accent).frame(width: 22).padding(.top, 2)
                        VStack(alignment: .leading, spacing: 3) {
                            Text(row.title).font(Theme.Font.bodyStrong).multilineTextAlignment(.leading)
                            Text([row.date.map { Comms.day($0, today: loader.value?.today ?? "") }, row.kind.capitalized]
                                    .compactMap { $0 }.joined(separator: " · "))
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                            Text(row.reason).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                                .fixedSize(horizontal: false, vertical: true)
                            if !row.who.isEmpty { Label("Talk to \(row.who)", systemImage: "person.fill").font(Theme.Font.caption) }
                            if !row.topic.isEmpty { Label("About \(row.topic)", systemImage: "text.bubble").font(Theme.Font.caption) }
                        }
                        .foregroundStyle(Theme.Palette.textPrimary)
                        Spacer(minLength: 0)
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                            .padding(.top, 4)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            Text("From the Shuttle: events, press, podcasts and showcases worth turning up to.")
                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
        }
    }
}

/// One post on the calendar: its channel, title and where it's up to.
struct PostRow: View {
    let post: ContentPost

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: Comms.kindSymbol(post.channelKind)).foregroundStyle(Theme.Palette.accent).frame(width: 22).padding(.top, 2)
            VStack(alignment: .leading, spacing: 2) {
                Text(post.title).font(Theme.Font.bodyStrong).multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                Text(([post.channel ?? "No channel"] + (post.alsoOn.isEmpty ? [] : ["also " + post.alsoOn.joined(separator: ", ")]))
                        .joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            Spacer(minLength: 0)
            Label(Comms.status(post.status), systemImage: Comms.statusSymbol(post.status))
                .font(Theme.Font.caption)
                .foregroundStyle(post.status == "posted" ? Theme.Palette.success : post.status == "ready" ? Theme.Palette.accent : Theme.Palette.textSecondary)
        }
        .padding(.vertical, 2)
        .contentShape(Rectangle())
    }
}

enum CommsWords {
    /// Where an idea came from, in a word or two.
    static func origin(_ origin: String) -> String? {
        if origin.hasPrefix("crew:") { return "from \(origin.dropFirst(5))" }
        if origin.hasPrefix("project:") { return "from a project" }
        if origin.hasPrefix("mission:") { return "from a mission" }
        if origin.hasPrefix("inbox:") { return "from your inbox" }
        return nil
    }
}

// MARK: Sheets

/// A new idea, typed or flagged from another room (then it starts filled in).
struct IdeaSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var start: NewIdea
    var save: (NewIdea) -> Void
    @FocusState private var focused: Bool

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("What's the idea?", text: $start.title, axis: .vertical).focused($focused)
                    TextField("Notes: the angle, why now", text: $start.notes, axis: .vertical).lineLimit(2...5)
                }
                Section {
                    Picker("Posting as", selection: $start.side) {
                        ForEach(Comms.sides, id: \.key) { Text($0.label).tag($0.key) }
                    }
                } footer: {
                    Text("It waits in Comms until you plan it for a channel.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle("Post-worthy")
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Add") {
                        start.title = start.title.trimmingCharacters(in: .whitespacesAndNewlines)
                        save(start)
                        UINotificationFeedbackGenerator().notificationOccurred(.success)
                        dismiss()
                    }
                    .disabled(start.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .onAppear { focused = start.title.isEmpty }
        }
        .presentationDetents([.medium, .large])
    }
}

/// Plan an idea for one or more channels, with an optional date.
private struct PlanSheet: View {
    @Environment(\.dismiss) private var dismiss
    let post: ContentPost
    let channels: [CommsChannel]
    var save: (PlanRequest) -> Void
    @State private var chosen: Set<Int> = []
    @State private var dated = true
    @State private var day = Date.now

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    ForEach(channels) { channel in
                        Button {
                            if chosen.contains(channel.id) { chosen.remove(channel.id) } else { chosen.insert(channel.id) }
                        } label: {
                            HStack {
                                Label(channel.name, systemImage: Comms.kindSymbol(channel.kind)).foregroundStyle(Theme.Palette.textPrimary)
                                Spacer()
                                Image(systemName: chosen.contains(channel.id) ? "checkmark.circle.fill" : "circle")
                                    .foregroundStyle(chosen.contains(channel.id) ? Theme.Palette.accent : Theme.Palette.textFaint)
                            }
                        }
                    }
                } header: {
                    Text("Where")
                } footer: {
                    Text("Pick more than one to plan it everywhere at once, like a video with a teaser and a write-up.")
                }
                Section {
                    Toggle("Pick a date", isOn: $dated)
                    if dated { DatePicker("Date", selection: $day, displayedComponents: .date) }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle(post.title)
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Plan") {
                        let ordered = channels.map(\.id).filter(chosen.contains)
                        save(PlanRequest(channelIds: ordered, plannedOn: dated ? NavCalendar.key(day) : nil))
                        dismiss()
                    }
                    .disabled(chosen.isEmpty)
                }
            }
        }
        .presentationDetents([.medium, .large])
    }
}
