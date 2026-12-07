import SwiftUI

/// The Rec Room: what he's watching, playing, reading and listening to. "I've got N minutes" picks what fits from his
/// own list by plain rules (gentler when energy is low or it's late), and the release tracker shelves new seasons and
/// things like what he rated highly. Opens from cache; every tap works offline and syncs later.
struct RecRoomView: View {
    @Environment(AppModel.self) var app
    @State var loader = ScreenLoader<RecScreen>(key: "rec", path: "api/v2/rec")
    @State private var minutes = 45
    @State private var editing: RecItem?
    @State private var rating: RecItem?
    @State private var checking = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let screen = loader.value {
                    picksCard(screen)
                    playingCard(screen)
                    nextCard(screen)
                    releasesCard(screen)
                    if !screen.history.isEmpty { historyCard(screen) }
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
        .task { await loader.load(using: app) }
        .navigationTitle("Rec Room")
        .toolbarTitleDisplayMode(.large)
        .sheet(item: $editing) { row in
            RecItemEditor(row: row, kinds: loader.value?.kinds ?? [], isNew: !(loader.value?.all ?? []).contains { $0.key == row.key },
                          save: save, remove: remove)
        }
        .confirmationDialog(rating.map { "How was \($0.title)?" } ?? "", isPresented: Binding(get: { rating != nil }, set: { if !$0 { rating = nil } }),
                            titleVisibility: .visible, presenting: rating) { row in
            ForEach((1...5).reversed(), id: \.self) { stars in
                Button(String(repeating: "★", count: stars)) { finish(row, rating: stars) }
            }
            Button("Finished, no rating") { finish(row, rating: nil) }
        }
    }

    // MARK: I've got N minutes

    private func picksCard(_ screen: RecScreen) -> some View {
        Card {
            SectionTitle(text: "I've got…")
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: Theme.Space.s) {
                    ForEach(screen.picks.map(\.minutes), id: \.self) { choice in
                        Button { minutes = choice } label: {
                            Text(Self.minutesWords(choice))
                                .font(Theme.Font.caption)
                                .padding(.horizontal, 12).padding(.vertical, 8)
                                .foregroundStyle(minutes == choice ? Theme.Palette.background : Theme.Palette.textPrimary)
                                .background(minutes == choice ? Theme.Palette.accent : Theme.Palette.surface, in: Capsule())
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(minutes == choice ? .isSelected : [])
                    }
                }
            }
            let rows = screen.picks(for: minutes)
            if rows.isEmpty {
                hint(screen.all.isEmpty ? "Add what you want to watch, play, read or hear, and this picks what fits the time you've got."
                                        : "Nothing on your list fits \(Self.minutesWords(minutes)). Try a longer stretch.")
            }
            ForEach(rows, id: \.key) { row in
                Button { editing = row } label: {
                    line(row, detail: row.why ?? row.detail(kinds: screen.kinds), lit: true)
                }
                .buttonStyle(.plain)
            }
            if screen.gentle && !rows.isEmpty {
                hint("Keeping it easy tonight.")
            }
        }
    }

    static func minutesWords(_ minutes: Int) -> String {
        minutes < 60 ? "\(minutes) min" : minutes % 60 == 0 ? "\(minutes / 60) hr" : "\(minutes / 60) hr \(minutes % 60)"
    }

    // MARK: Lists

    private func playingCard(_ screen: RecScreen) -> some View {
        Card {
            header("Now playing", add: "Add something you're into") { editing = start(screen, status: "playing") }
            if screen.playing.isEmpty { hint("Nothing on the go. Start something from up next.") }
            ForEach(screen.playing, id: \.key) { row in
                VStack(alignment: .leading, spacing: Theme.Space.xs) {
                    Button { editing = row } label: { line(row, detail: row.detail(kinds: screen.kinds), lit: true) }
                        .buttonStyle(.plain)
                    HStack(spacing: Theme.Space.m) {
                        if row.hasEpisodes {
                            Button(row.kind == "show" ? "Watched it" : "Heard it", systemImage: "forward.end.fill") { save(row.advanced()) }
                        }
                        Button("Finished", systemImage: "flag.checkered") { rating = row }
                    }
                    .font(Theme.Font.caption).tint(Theme.Palette.accent)
                    .padding(.leading, 32)
                }
            }
        }
    }

    private func nextCard(_ screen: RecScreen) -> some View {
        Card {
            header("Up next", add: "Add to up next") { editing = start(screen, status: "want") }
            if screen.next.isEmpty { hint("Shows, films, games, books and podcasts you want to get to.") }
            ForEach(screen.next, id: \.key) { row in
                HStack {
                    Button { editing = row } label: { line(row, detail: row.detail(kinds: screen.kinds), lit: false) }
                        .buttonStyle(.plain)
                    Button("Start \(row.title)", systemImage: "play.fill") {
                        var started = row
                        started.status = "playing"
                        save(started)
                    }
                    .labelStyle(.iconOnly).tint(Theme.Palette.accent)
                }
            }
        }
    }

    private func historyCard(_ screen: RecScreen) -> some View {
        Card {
            DisclosureGroup("Finished (\(screen.history.count))") {
                ForEach(screen.history, id: \.key) { row in
                    Button { editing = row } label: {
                        line(row, detail: [row.detail(kinds: screen.kinds), row.rating.map { String(repeating: "★", count: $0) } ?? ""]
                            .filter { !$0.isEmpty }.joined(separator: " · "), lit: false)
                    }
                    .buttonStyle(.plain)
                }
            }
            .font(Theme.Font.caption).tint(Theme.Palette.textSecondary)
        }
    }

    // MARK: The release tracker

    private func releasesCard(_ screen: RecScreen) -> some View {
        let shelves = screen.releases
        return Card {
            HStack {
                SectionTitle(text: "Coming up")
                Spacer()
                if shelves.missing.count < 2 {
                    Button(checking ? "Checking…" : "Check now", systemImage: "arrow.clockwise") { check() }
                        .font(Theme.Font.caption).tint(Theme.Palette.accent).disabled(checking)
                }
            }
            if !shelves.missing.isEmpty {
                hint(Self.keysHint(shelves.missing))
            }
            if shelves.coming.isEmpty && shelves.missing.count < 2 {
                hint("No new seasons or releases found yet. Rate what you finish and it learns what to look for.")
            }
            ForEach(shelves.coming) { release in releaseRow(release) }
            if !shelves.like.isEmpty {
                SectionTitle(text: "You might like").padding(.top, Theme.Space.s)
                ForEach(shelves.like) { release in releaseRow(release) }
            }
        }
    }

    static func keysHint(_ missing: [String]) -> String {
        let what = missing == ["TMDB", "RAWG"] ? "films, shows and games" : missing == ["TMDB"] ? "films and shows" : "games"
        return "To track new releases of \(what), add your own \(missing.joined(separator: " and ")) key to the ship's .env."
    }

    private func releaseRow(_ release: RecRelease) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: RecItem.symbol(release.kind)).foregroundStyle(Theme.Palette.accent).frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(release.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                Text([release.when, release.reason].filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                HStack(spacing: Theme.Space.m) {
                    Button("Add to list", systemImage: "plus") { act(release, "add") }
                    Button("Not for me", systemImage: "hand.thumbsdown") { act(release, "not-for-me") }
                        .tint(Theme.Palette.textSecondary)
                }
                .font(Theme.Font.caption).tint(Theme.Palette.accent)
            }
            Spacer(minLength: 0)
        }
    }

    // MARK: Bits

    private func header(_ title: String, add label: String, _ action: @escaping () -> Void) -> some View {
        HStack {
            SectionTitle(text: title)
            Spacer()
            Button("Add", systemImage: "plus", action: action)
                .font(Theme.Font.caption).tint(Theme.Palette.accent)
                .accessibilityLabel(label)
        }
    }

    private func hint(_ text: String) -> some View {
        Text(text).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
    }

    private func line(_ row: RecItem, detail: String, lit: Bool) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: row.symbol)
                .foregroundStyle(lit ? Theme.Palette.accent : Theme.Palette.textSecondary)
                .frame(width: 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(row.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    .multilineTextAlignment(.leading)
                if !detail.isEmpty {
                    Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        .multilineTextAlignment(.leading)
                }
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }

    private func start(_ screen: RecScreen, status: String) -> RecItem {
        var row = RecItem.blank(sitting: screen.kinds.first?.minutes ?? 45)
        row.status = status
        return row
    }

    // MARK: Changes (optimistic, then the queue)

    private func place(_ row: RecItem, in screen: inout RecScreen) {
        screen.playing.removeAll { $0.key == row.key }
        screen.next.removeAll { $0.key == row.key }
        screen.history.removeAll { $0.key == row.key }
        for index in screen.picks.indices { screen.picks[index].rows.removeAll { $0.key == row.key } }
        switch row.status {
        case "playing": screen.playing.insert(row, at: 0)
        case "want": screen.next.append(row)
        case "done": screen.history.insert(row, at: 0)
        default: break
        }
    }

    private func save(_ row: RecItem) {
        var out = row
        out.title = out.title.trimmingCharacters(in: .whitespaces)
        out.progress = out.progressWords
        loader.update { place(out, in: &$0) }
        Task { await app.saveRec(out); settle() }
    }

    private func finish(_ row: RecItem, rating stars: Int?) {
        var done = row
        done.status = "done"
        done.rating = stars ?? row.rating
        loader.update { place(done, in: &$0) }
        Task { await app.finishRec(row.key, rating: stars); settle() }
    }

    private func remove(_ row: RecItem) {
        var gone = row
        gone.status = "removed"
        loader.update { place(gone, in: &$0) }
        Task { await app.removeRec(row.key); settle() }
    }

    private func act(_ release: RecRelease, _ action: String) {
        loader.update { screen in
            screen.releases.coming.removeAll { $0.id == release.id }
            screen.releases.like.removeAll { $0.id == release.id }
        }
        Task { await app.releaseAction(release.id, action); settle() }
    }

    private func check() {
        checking = true
        Task {
            await app.checkReleases()
            await loader.refresh(using: app)
            checking = false
        }
    }

    private func settle() {
        Task { if app.pendingWrites == 0 { await loader.refresh(using: app) } }
    }
}

/// One thing on the list: what it is, where he's up to, how long a sitting is, and whether it needs focus.
struct RecItemEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: RecItem
    let kinds: [RecKind]
    let isNew: Bool
    let save: (RecItem) -> Void
    let remove: (RecItem) -> Void

    private static let statuses = [("want", "Up next"), ("playing", "Now playing"), ("done", "Finished"), ("dropped", "Gave up")]

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Kind", selection: $row.kind) {
                        ForEach(kinds) { kind in Label(kind.single, systemImage: RecItem.symbol(kind.key)).tag(kind.key) }
                    }
                    TextField(placeholder, text: $row.title)
                    Picker("Where it's at", selection: $row.status) {
                        ForEach(Self.statuses, id: \.0) { Text($0.1).tag($0.0) }
                    }
                }
                Section {
                    if row.kind == "show" {
                        Stepper("Season \(row.season ?? 1)", value: number(\.season, fallback: 1), in: 1...100)
                        Stepper(row.episode.map { "Episode \($0)" } ?? "Not started", value: number(\.episode, fallback: 0), in: 0...500)
                        Stepper(row.episodes.map { "\($0) episodes a season" } ?? "Episodes a season: not set", value: number(\.episodes, fallback: 0), in: 0...500)
                    } else if row.kind == "podcast" {
                        Stepper(row.episode.map { "Episode \($0)" } ?? "Not started", value: number(\.episode, fallback: 0), in: 0...500)
                    } else if row.kind == "book" {
                        TextField("Chapter (or where you're up to)", text: $row.chapter)
                    } else if row.kind == "game" {
                        Stepper(row.percent.map { "\($0)% through" } ?? "How far through: not set", value: number(\.percent, fallback: 0), in: 0...100, step: 10)
                    }
                } header: {
                    Text("Up to")
                }
                Section {
                    Stepper("\(RecRoomView.minutesWords(row.minutes ?? defaultMinutes)) a sitting", value: Binding(
                        get: { row.minutes ?? defaultMinutes }, set: { row.minutes = $0 }), in: 5...300, step: 5)
                    Toggle("Needs focus", isOn: Binding(get: { row.effort == "focused" }, set: { row.effort = $0 ? "focused" : "easy" }))
                } footer: {
                    Text("Picks leave out things that need focus when your energy's low or it's late.")
                }
                if row.status == "done" {
                    Section("Rating") {
                        Picker("Rating", selection: Binding(get: { row.rating ?? 0 }, set: { row.rating = $0 == 0 ? nil : $0 })) {
                            Text("None").tag(0)
                            ForEach(1...5, id: \.self) { Text(String(repeating: "★", count: $0)).tag($0) }
                        }
                        .pickerStyle(.segmented)
                    }
                }
                Section("Notes") {
                    TextField("Who recommended it, where to watch", text: $row.notes, axis: .vertical).lineLimit(2...6)
                }
                if !isNew {
                    Section { Button("Remove", role: .destructive) { remove(row); dismiss() } }
                }
            }
            .editorChrome(isNew ? "Add to the Rec Room" : row.title, canSave: filled(row.title)) { save(row) }
        }
    }

    private var defaultMinutes: Int { kinds.first { $0.key == row.kind }?.minutes ?? row.sitting }

    private var placeholder: String {
        switch row.kind {
        case "film": "Arrival"
        case "game": "Balatro"
        case "book": "Piranesi"
        case "podcast": "Hardcore History"
        default: "Severance"
        }
    }

    /// A stepper over an optional number: 0 (or below the fallback) means not set.
    private func number(_ path: WritableKeyPath<RecItem, Int?>, fallback: Int) -> Binding<Int> {
        Binding(get: { row[keyPath: path] ?? fallback }, set: { row[keyPath: path] = $0 == 0 ? nil : $0 })
    }
}
