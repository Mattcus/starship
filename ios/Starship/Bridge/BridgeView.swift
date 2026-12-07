import SwiftUI

/// The Bridge: next action, free time, today's commitments, goal highlights and crew notes, from /api/v2/bridge.
struct BridgeView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<BridgeResponse>(key: "bridge", path: "api/v2/bridge")

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                QuickCaptureBar { Task { await afterWrite() } }
                if let calm = loader.value?.calm {
                    CalmBanner(calm: calm) {
                        loader.update { $0.calm = nil }
                        Task { await app.endCalm(); await afterWrite() }
                    }
                }
                if let bridge = loader.value {
                    BridgeContent(bridge: bridge, pendingCaptures: app.pendingCaptures, actions: actions(for: bridge))
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .navigationTitle("Bridge")
        .toolbarTitleDisplayMode(.large)
        .toolbar {
            NavigationLink(value: TrophyRoute.value) {
                Image(systemName: "trophy")
                    .overlay(alignment: .topTrailing) {
                        if let new = loader.value?.trophies?.new, new > 0 {
                            Text("\(new)").font(Theme.Font.badge).foregroundStyle(Theme.Palette.textPrimary)
                                .padding(.horizontal, 4).background(Theme.Palette.badge, in: Capsule())
                                .offset(x: 10, y: -8)
                        }
                    }
            }
            .accessibilityLabel(trophyLabel)
            NavigationLink(value: SearchView.route) { Image(systemName: "magnifyingglass") }
                .accessibilityLabel("Search")
        }
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    private var trophyLabel: String {
        let new = loader.value?.trophies?.new ?? 0
        return new > 0 ? "Trophy room, \(new) new" : "Trophy room"
    }

    /// Every change shows at once, is sent (or queued if offline), then the Bridge reloads so every panel re-plans.
    private func afterWrite() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func actions(for bridge: BridgeResponse) -> BridgeActions {
        BridgeActions(
            chooseDayType: { option in
                loader.update { $0.context?.choose(option) }
                Task { await app.setDayType(option?.key, for: bridge.context?.date ?? bridge.date); await afterWrite() }
            },
            doingIt: { item in
                guard let project = item.questId else { return }
                UIImpactFeedbackGenerator(style: .medium).impactOccurred()
                Task { await app.startTimer(projectId: project, taskId: item.missionId, title: item.title) }
            },
            answer: { item, response in
                withAnimation(.snappy) { loader.update { $0.topThree?.removeAll { $0.key == item.key } } }
                Task { await app.answer(item, response); await afterWrite() }
            },
            tickInbox: { entry in
                withAnimation(.snappy) { loader.update { $0.inbox?.removeAll { $0.id == entry.id } } }
                Task { await app.changeInbox(entry.id, status: "done"); await afterWrite() }
            },
            moveInbox: { entry, room in
                withAnimation(.snappy) { loader.update { $0.inbox?.removeAll { $0.id == entry.id } } }
                Task { await app.changeInbox(entry.id, room: room); await afterWrite() }
            },
            inboxToMission: { entry, project in
                withAnimation(.snappy) { loader.update { $0.inbox?.removeAll { $0.id == entry.id } } }
                Task { await app.inboxToMission(entry.id, projectId: project.id); await afterWrite() }
            },
            tickHabit: { habit in
                let done = !habit.doneToday
                if done { UINotificationFeedbackGenerator().notificationOccurred(.success) }
                loader.update { bridge in
                    guard let index = bridge.habits?.habits.firstIndex(where: { $0.id == habit.id }) else { return }
                    bridge.habits?.habits[index].setToday(done)
                }
                Task { await app.setHabitDay(habit.id, done: done); await afterWrite() }
            },
            wearOutfit: { outfit in
                let pick = outfit.pick
                loader.update { $0.outfit?.worn = WearRecord(id: nil, date: outfit.date, itemIds: pick.itemIds, outfitId: pick.saved?.id,
                                                             source: pick.saved == nil ? "pick" : "saved") }
                Task {
                    await app.wear(pick.itemIds, date: outfit.date, source: pick.saved == nil ? "pick" : "saved", outfitId: pick.saved?.id)
                    await afterWrite()
                }
            },
            hideEvening: {
                withAnimation(.snappy) { loader.update { $0.evening = nil } }
                Task { await app.hideEvening() }
            })
    }
}

struct BridgeActions {
    var chooseDayType: (DayOverrideOption?) -> Void = { _ in }
    /// "Doing it" on a paid hourly mission: starts the timer.
    var doingIt: (NowItem) -> Void = { _ in }
    var answer: (TopItem, String) -> Void = { _, _ in }
    var tickInbox: (InboxEntry) -> Void = { _ in }
    var moveInbox: (InboxEntry, String) -> Void = { _, _ in }
    var inboxToMission: (InboxEntry, ProjectRef) -> Void = { _, _ in }
    var tickHabit: (HabitRow) -> Void = { _ in }
    var wearOutfit: (BridgeOutfit) -> Void = { _ in }
    var hideEvening: () -> Void = {}
}

struct BridgeContent: View {
    let bridge: BridgeResponse
    var pendingCaptures: [String] = []
    var actions = BridgeActions()

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            if let context = bridge.context, context.isToday() {
                DayCard(context: context, choose: actions.chooseDayType)
            }

            TimerBar()

            Card(tint: Theme.Palette.surfaceRaised) {
                SectionTitle(text: bridge.now.headline)
                if let primary = bridge.now.primary {
                    nowRow(primary, prominent: true)
                    doingIt(primary)
                } else {
                    Text("Nothing pressing. Enjoy it.").font(Theme.Font.heading)
                }
                if let secondary = bridge.now.secondary {
                    Divider().overlay(Theme.Palette.textFaint)
                    nowRow(secondary, prominent: false)
                }
                if let outfit = bridge.outfit {
                    Divider().overlay(Theme.Palette.textFaint)
                    BridgeOutfitRow(outfit: outfit, wear: actions.wearOutfit)
                }
            }

            if let wrap = bridge.evening {
                EveningCard(wrap: wrap, hide: actions.hideEvening)
            }

            if let week = bridge.weekPlan, week.offer {
                WeekPlanEntry(line: week)
            }

            if let top = bridge.topThree {
                TopThreeCard(items: top, answer: actions.answer)
            }

            if let habits = bridge.habits, !habits.habits.isEmpty || habits.routine != nil {
                HabitsNowCard(habits: habits, tick: actions.tickHabit)
            } else if bridge.habits != nil {
                NavigationLink(value: HabitRoute.list) {
                    Card {
                        HStack {
                            Label("Habits and routines", systemImage: "checkmark.circle").font(Theme.Font.body)
                                .foregroundStyle(Theme.Palette.textSecondary)
                            Spacer()
                            Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                        }
                    }
                }
                .buttonStyle(.plain)
            }

            if let week = bridge.weekPlan, !week.offer {
                WeekPlanEntry(line: week)
            }

            if bridge.now.nextEvent != nil || !(bridge.upNext ?? []).isEmpty {
                UpNextCard(nextEvent: bridge.now.nextEvent, items: bridge.upNext ?? [])
            }

            if let inbox = bridge.inbox {
                InboxCard(items: inbox, openCount: max(bridge.inboxOpen ?? inbox.count, inbox.count) + pendingCaptures.count,
                          pending: pendingCaptures, projects: bridge.projects ?? [], tick: actions.tickInbox,
                          move: actions.moveInbox, makeMission: actions.inboxToMission)
            }

            if let brief = bridge.brief {
                BriefCard(brief: brief)
            }

            HStack(spacing: Theme.Space.m) {
                stat(title: "Work time today", value: bridge.freeMinutesToday.map(Self.duration) ?? "–", symbol: "clock")
                stat(title: "Approvals", value: "\(bridge.approvalsPending)", symbol: "checkmark.seal")
            }

            Card {
                SectionTitle(text: "Today's commitments")
                if bridge.commitments.isEmpty {
                    Text("None set for today.").foregroundStyle(Theme.Palette.textSecondary)
                }
                ForEach(bridge.commitments) { item in
                    Label(item.title, systemImage: item.status == "done" ? "checkmark.circle.fill" : "circle")
                        .foregroundStyle(item.status == "done" ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                }
            }

            if let freedom = bridge.freedom, freedom.targetCents != nil {
                NavigationLink(value: "vault") { FreedomGoalCard(freedom: freedom) }
                    .buttonStyle(.plain)
            }

            if !bridge.goals.isEmpty {
                Card {
                    SectionTitle(text: "Goals and quests")
                    ForEach(bridge.goals) { goal in
                        NavigationLink(value: goal.room.flatMap { $0.isEmpty ? nil : $0 } ?? "bridge") {
                            VStack(alignment: .leading, spacing: Theme.Space.xs) {
                                HStack {
                                    Text(goal.title).font(Theme.Font.bodyStrong)
                                    Spacer()
                                    if let percent = goal.progressPercent {
                                        Text("\(percent)%").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                                    }
                                    if let room = goal.room, !room.isEmpty, room != "bridge" {
                                        Image(systemName: RoomArt.symbol(for: room)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                                    }
                                }
                                ProgressView(value: Double(goal.progressPercent ?? 0), total: 100).tint(Theme.Palette.accent)
                            }
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .disabled((goal.room ?? "bridge").isEmpty || goal.room == "bridge")
                    }
                }
            }

            if !bridge.crewNotes.isEmpty || !bridge.crewActivity.isEmpty {
                Card {
                    SectionTitle(text: "From the crew")
                    ForEach(bridge.crewNotes, id: \.self) { note in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(note.speaker).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                            Text(note.message).font(Theme.Font.body)
                        }
                    }
                    ForEach(bridge.crewActivity) { item in
                        HStack(alignment: .top, spacing: Theme.Space.s) {
                            CrewChatLink(crew: item.member) { CrewBubble(crew: item.member, size: 28) }
                            VStack(alignment: .leading, spacing: 2) {
                                Text(item.title).font(Theme.Font.bodyStrong)
                                Text(item.message).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(3)
                            }
                        }
                    }
                }
            }
        }
        .foregroundStyle(Theme.Palette.textPrimary)
    }

    private func nowRow(_ item: NowItem, prominent: Bool) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            if let label = item.label, !label.isEmpty {
                Text(label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            }
            Text(item.title).font(prominent ? Theme.Font.title : Theme.Font.bodyStrong)
            if let quest = item.quest, !quest.isEmpty {
                Text(quest).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if let detail = item.detail, !detail.isEmpty {
                Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    /// "Doing it" starts the timer on paid hourly work, or opens the mission's project.
    @ViewBuilder private func doingIt(_ item: NowItem) -> some View {
        if item.missionId != nil, let project = item.questId {
            HStack {
                if item.timer == true {
                    Button { actions.doingIt(item) } label: { Label("Doing it", systemImage: "play.fill") }
                        .buttonStyle(.borderedProminent).tint(Theme.Palette.accent).foregroundStyle(Theme.Palette.background)
                } else {
                    NavigationLink(value: ProjectRoute.value(for: project)) { Label("Doing it", systemImage: "arrow.right") }
                        .buttonStyle(.bordered).tint(Theme.Palette.accent)
                }
            }
            .font(Theme.Font.bodyStrong)
            .padding(.top, Theme.Space.xs)
        }
    }

    private func stat(title: String, value: String, symbol: String) -> some View {
        Card {
            Label(title, systemImage: symbol).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            Text(value).font(Theme.Font.heading)
        }
    }

    static func duration(_ minutes: Int) -> String {
        minutes >= 60 ? "\(minutes / 60)h \(String(format: "%02d", minutes % 60))m" : "\(minutes) min"
    }
}

/// The habits and routine that fit this part of the day.
struct HabitsNowCard: View {
    let habits: BridgeHabits
    let tick: (HabitRow) -> Void

    var body: some View {
        Card {
            HStack {
                SectionTitle(text: "Habits · \(HabitWords.slot(habits.slot ?? "any"))")
                Spacer()
                NavigationLink(value: HabitRoute.list) {
                    Text("All").font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                }
            }
            if let routine = habits.routine {
                NavigationLink(value: HabitRoute.routine(routine.id)) {
                    HStack(spacing: Theme.Space.m) {
                        Image(systemName: "play.circle.fill").font(.system(size: 26)).foregroundStyle(Theme.Palette.accent)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(routine.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                            Text("\(routine.steps.count) steps · \(routine.minutes) min").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                        }
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            ForEach(habits.habits) { habit in
                HabitTickRow(habit: habit) { tick(habit) }
            }
            if habits.laterToday > 0 {
                Text("\(habits.laterToday) more later today").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }
}

/// The freedom milestones as the Bridge's income goal: how far outside income is towards replacing the day job.
struct FreedomGoalCard: View {
    let freedom: FreedomInfo

    var body: some View {
        Card {
            HStack {
                SectionTitle(text: "Freedom")
                Spacer()
                Image(systemName: RoomArt.symbol(for: "vault")).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
            }
            HStack(alignment: .firstTextBaseline) {
                Text("\(freedom.percent ?? 0)%").font(Theme.Font.heading).foregroundStyle(Theme.Palette.accent)
                Text("of the day job replaced · \(Vault.money(freedom.currentCents)) of \(Vault.money(freedom.targetCents ?? 0)) a month")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            FreedomMeter(freedom: freedom)
            FreedomMarks(freedom: freedom)
        }
        .contentShape(Rectangle())
    }
}
