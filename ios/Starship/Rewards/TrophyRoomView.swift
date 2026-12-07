import SwiftUI

/// Routes: "trophies" opens the trophy room from the Bridge.
enum TrophyRoute {
    static let value = "trophies"
}

/// The trophy room (Phase 5 slice I): every trophy and badge with what it was for and when, what each unlocked
/// (decorations he places in rooms, crew looks for the crew editor), and real treats if he's switched them on.
/// Plain rules award everything; nothing here is bought for him.
struct TrophyRoomView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<RewardsScreen>(key: "rewards", path: "api/v2/rewards")
    @State private var editingTreat: TreatRecord?
    @State private var showAll = false
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let screen = loader.value {
                    header(screen)
                    shelf(screen)
                    decorCard(screen)
                    looksCard(screen)
                    treatsCard(screen)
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
        .navigationTitle("Trophy room")
        .toolbarTitleDisplayMode(.large)
        .refreshable { await loader.refresh(using: app) }
        .task {
            await loader.load(using: app)
            await markSeen()
        }
        .sheet(item: $editingTreat) { row in
            TreatEditor(row: row, quests: loader.value?.quests ?? [], goals: loader.value?.goals ?? [],
                        isNew: !(loader.value?.treats ?? []).contains { $0.key == row.key }, save: saveTreat, remove: removeTreat)
        }
        .alert("Can't do that", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK") { problem = nil }
        } message: {
            Text(problem ?? "")
        }
    }

    // MARK: Trophies and badges

    private func header(_ screen: RewardsScreen) -> some View {
        HStack(spacing: Theme.Space.m) {
            tally(screen.counts.trophies, "trophy", "trophies", symbol: "trophy.fill", tint: Theme.Palette.gold)
            tally(screen.counts.badges, "badge", "badges", symbol: "rosette", tint: Theme.Palette.silver)
            tally(screen.unlocks.count, "unlock", "unlocks", symbol: "lock.open.fill", tint: Theme.Palette.accent)
        }
    }

    private func tally(_ count: Int, _ word: String, _ words: String, symbol: String, tint: Color) -> some View {
        Card {
            Image(systemName: symbol).font(Theme.Font.heading).foregroundStyle(tint)
            Text("\(count)").font(Theme.Font.title).foregroundStyle(Theme.Palette.textPrimary)
            Text(count == 1 ? word : words).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
        }
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder private func shelf(_ screen: RewardsScreen) -> some View {
        Card {
            SectionTitle(text: "The shelf")
            if screen.trophies.isEmpty {
                hint("Finish a quest, reach a goal, keep a streak going or level up a skill, and trophies land here. Each one unlocks something for the ship.")
            }
            let shown = showAll ? screen.trophies : Array(screen.trophies.prefix(8))
            ForEach(shown) { trophy in trophyRow(trophy) }
            if screen.trophies.count > 8 {
                Button(showAll ? "Show fewer" : "Show all \(screen.trophies.count)") { withAnimation(.snappy) { showAll.toggle() } }
                    .font(Theme.Font.caption).tint(Theme.Palette.accent)
            }
            if let next = screen.nextUnlock {
                Divider().overlay(Theme.Palette.track)
                Label("Next trophy unlocks: \(next.label)", systemImage: "gift")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
    }

    private func trophyRow(_ trophy: TrophyRecord) -> some View {
        HStack(alignment: .top, spacing: Theme.Space.m) {
            Image(systemName: trophy.symbol)
                .font(Theme.Font.heading)
                .foregroundStyle(Theme.Palette.tier(trophy.tier))
                .frame(width: 34, height: 34)
                .background(Theme.Palette.tier(trophy.tier).opacity(0.16), in: Circle())
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: Theme.Space.xs) {
                    Text(trophy.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    if !trophy.seen {
                        Text("NEW").font(Theme.Font.badge).foregroundStyle(Theme.Palette.background)
                            .padding(.horizontal, 6).padding(.vertical, 1)
                            .background(Theme.Palette.accent, in: Capsule())
                    }
                }
                Text(trophy.detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                Text([trophy.earnedWords, trophy.unlock.map { "Unlocked: \($0.label)" }].compactMap { $0 }.filter { !$0.isEmpty }
                        .joined(separator: " · "))
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
        .accessibilityElement(children: .combine)
    }

    // MARK: Decorations

    @ViewBuilder private func decorCard(_ screen: RewardsScreen) -> some View {
        Card {
            SectionTitle(text: "Decorations")
            if screen.decorations.isEmpty {
                hint("Pieces for the rooms: a plant, a lamp, a fish tank. Up to \(screen.decorPerRoom) in each room.")
            }
            ForEach(screen.decorations) { piece in
                HStack(spacing: Theme.Space.m) {
                    Image(systemName: piece.symbol).foregroundStyle(Theme.Palette.accent).frame(width: 28)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(piece.label).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Text(piece.room.isEmpty ? "Put away" : "In the \(screen.roomName(piece.room))")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    Spacer()
                    Menu {
                        ForEach(screen.rooms) { room in
                            Button {
                                place(piece, in: room.key, screen: screen)
                            } label: {
                                if room.key == piece.room { Label(room.name, systemImage: "checkmark") } else { Text(room.name) }
                            }
                        }
                        if !piece.room.isEmpty {
                            Divider()
                            Button("Put it away", systemImage: "archivebox") { place(piece, in: "", screen: screen) }
                        }
                    } label: {
                        Text(piece.room.isEmpty ? "Place" : "Move").font(Theme.Font.caption)
                    }
                    .tint(Theme.Palette.accent)
                    .accessibilityLabel("Place the \(piece.label)")
                }
            }
        }
    }

    // MARK: Crew looks

    @ViewBuilder private func looksCard(_ screen: RewardsScreen) -> some View {
        Card {
            SectionTitle(text: "Crew looks")
            if screen.looks.isEmpty {
                hint("Hats, shades and jackets for the crew. Once unlocked, fit them in any crew member's look.")
            } else {
                ForEach(screen.looks) { look in
                    Label(look.label, systemImage: look.symbol)
                        .font(Theme.Font.body).foregroundStyle(Theme.Palette.textPrimary)
                }
                Text("Fit them from a crew member's chat: Customise.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
    }

    // MARK: Real treats

    @ViewBuilder private func treatsCard(_ screen: RewardsScreen) -> some View {
        Card {
            Toggle(isOn: Binding(get: { screen.treatsOn }, set: { setTreats($0) })) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Real treats").font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                    Text("Set your own: finish the EP, then new headphones. The Vault says if it fits.")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            .tint(Theme.Palette.accent)
            if screen.treatsOn {
                if let budget = screen.budget {
                    Text("\(Vault.money(budget.spareCents)) spare this month after the tax set-aside")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                }
                ForEach(screen.treats, id: \.key) { treat in treatRow(treat) }
                Button("Add a treat", systemImage: "plus") { editingTreat = .blank() }
                    .font(Theme.Font.bodyStrong).tint(Theme.Palette.accent)
            }
        }
    }

    private func treatRow(_ treat: TreatRecord) -> some View {
        Button { editingTreat = treat } label: {
            HStack(alignment: .top, spacing: Theme.Space.m) {
                Image(systemName: treat.status == "earned" ? "gift.fill" : treat.status == "had" ? "checkmark.circle.fill" : "gift")
                    .foregroundStyle(treat.status == "waiting" ? Theme.Palette.textSecondary : Theme.Palette.success)
                    .frame(width: 28)
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text(treat.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                        Spacer()
                        if let cost = treat.costCents {
                            Text(Vault.money(cost)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                    }
                    Text(treat.statusWords).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    if let words = treat.budgetWords, treat.status != "had" {
                        Text(words).font(Theme.Font.caption)
                            .foregroundStyle(treat.budgetFits == true ? Theme.Palette.success : Theme.Palette.textFaint)
                    }
                }
            }
        }
        .buttonStyle(.plain)
    }

    private func hint(_ text: String) -> some View {
        Text(text).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
    }

    // MARK: Changes (shown at once, then the queue)

    private func markSeen() async {
        guard (loader.value?.counts.new ?? 0) > 0 else { return }
        // Let the NEW tags show for this visit; the ship forgets them for next time.
        await app.rewardsSeen()
    }

    private func place(_ piece: UnlockRecord, in room: String, screen: RewardsScreen) {
        if !room.isEmpty, screen.pieces(in: room, except: piece.key) >= screen.decorPerRoom {
            problem = "The \(screen.roomName(room)) already has \(screen.decorPerRoom) pieces. Put one away first."
            return
        }
        withAnimation(.snappy) { loader.update { $0.place(piece.key, in: room) } }
        Task { await app.placeDecor(piece.key, room: room) }
    }

    private func setTreats(_ on: Bool) {
        loader.update { $0.treatsOn = on }
        Task {
            await app.setTreats(on)
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }

    private func saveTreat(_ row: TreatRecord) {
        loader.update { screen in
            if let index = screen.treats.firstIndex(where: { $0.key == row.key }) { screen.treats[index] = row } else { screen.treats.append(row) }
        }
        Task {
            await app.saveTreat(row.body)
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }

    private func removeTreat(_ row: TreatRecord) {
        loader.update { $0.treats.removeAll { $0.key == row.key } }
        Task { await app.removeTreat(row.key) }
    }
}

/// A real treat: what it is, what earns it (a quest, a goal or something he names), and roughly what it costs.
struct TreatEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State var row: TreatRecord
    let quests: [TreatTarget]
    let goals: [TreatTarget]
    let isNew: Bool
    let save: (TreatRecord) -> Void
    let remove: (TreatRecord) -> Void
    @State private var cost = ""

    private static let kinds = [("quest", "A quest"), ("goal", "A goal"), ("other", "Something else")]

    private var targets: [TreatTarget] {
        var list = row.forKind == "goal" ? goals : quests
        if let id = row.forId, !list.contains(where: { $0.id == id }) { list.insert(TreatTarget(id: id, title: row.forTitle), at: 0) }
        return list
    }

    private var ready: Bool {
        filled(row.title) && (row.forKind == "other" ? filled(row.forTitle) : row.forId != nil)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("The treat: new headphones", text: $row.title)
                    TextField("Roughly what it costs", text: $cost).keyboardType(.decimalPad)
                }
                Section("Earned when you finish") {
                    Picker("What", selection: $row.forKind) {
                        ForEach(Self.kinds, id: \.0) { Text($0.1).tag($0.0) }
                    }
                    if row.forKind == "other" {
                        TextField("Play a gig", text: $row.forTitle)
                    } else {
                        Picker(row.forKind == "goal" ? "Goal" : "Quest", selection: Binding(get: { row.forId ?? -1 }, set: { id in
                            row.forId = id < 0 ? nil : id
                            row.forTitle = targets.first { $0.id == id }?.title ?? ""
                        })) {
                            Text("Pick one").tag(-1)
                            ForEach(targets) { Text($0.title).tag($0.id) }
                        }
                    }
                }
                if !isNew {
                    Section {
                        if row.status != "had" {
                            Button(row.status == "earned" ? "I've had it" : "Earned it already") {
                                row.status = row.status == "earned" ? "had" : "earned"
                                finish()
                            }
                        }
                        Button("Remove", role: .destructive) { remove(row); dismiss() }
                    }
                }
            }
            .editorChrome(isNew ? "Add a treat" : row.title, canSave: ready) { finish(dismissing: false) }
            .onAppear { cost = Dollars.text(row.costCents) }
            .onChange(of: row.forKind) { _, _ in
                if !targets.contains(where: { $0.id == row.forId }) { row.forId = nil }
            }
        }
    }

    private func finish(dismissing: Bool = true) {
        row.costCents = Dollars.cents(cost)
        save(row)
        if dismissing { dismiss() }
    }
}
