import SwiftUI

/// Routes: "week-plan" opens Sunday planning from the Bridge.
enum WeekPlanRoute {
    static let value = "week-plan"
}

/// Sunday planning (catch-up slice B): about ten minutes led by the Navigator. Look back, pick the week's focus, go
/// through the suggested blocks, see what's coming up, lock it in. Plain rules on the server; every answer is queued,
/// so it works offline from the cached plan.
struct WeekPlanView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<WeekPlanScreen>(key: "week-plan", path: "api/v2/week-plan")
    @State private var step = 0
    @State private var openBlock: GhostBlock?
    @State private var suggesting = false
    @State private var note: String?

    private static let steps = ["Look back", "Focus", "Blocks", "Coming up", "Lock in"]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let plan = loader.value {
                    stepper
                    guide(plan)
                    switch step {
                    case 0: lookBack(plan)
                    case 1: focus(plan)
                    case 2: blocks(plan)
                    case 3: comingUp(plan)
                    default: lockIn(plan)
                    }
                    if step < Self.steps.count - 1 {
                        Button { withAnimation(.snappy) { step += 1 } } label: {
                            Text("Next: \(Self.steps[step + 1])").font(Theme.Font.bodyStrong)
                                .frame(maxWidth: .infinity).padding(.vertical, 12)
                                .foregroundStyle(Theme.Palette.background)
                                .background(Theme.Palette.accent, in: Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                } else if let message = loader.errorMessage {
                    Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                } else {
                    ProgressView().tint(Theme.Palette.accent).frame(maxWidth: .infinity)
                }
                UpdatedStamp(date: loader.updatedAt).frame(maxWidth: .infinity)
            }
            .padding(Theme.Space.m)
        }
        .foregroundStyle(Theme.Palette.textPrimary)
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle(loader.value?.label ?? "Plan the week")
        .toolbarTitleDisplayMode(.inline)
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
        .sheet(item: $openBlock) { block in
            GhostSheet(block: block, answer: { accept in answer(block, accept: accept) }, move: { start in move(block, to: start) })
                .presentationDetents([.medium])
        }
    }

    // MARK: Steps

    private var stepper: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: Theme.Space.s) {
                ForEach(Self.steps.indices, id: \.self) { index in
                    Button { withAnimation(.snappy) { step = index } } label: {
                        Text("\(index + 1). \(Self.steps[index])").font(Theme.Font.caption)
                            .padding(.horizontal, 10).padding(.vertical, 6)
                            .foregroundStyle(index == step ? Theme.Palette.background : Theme.Palette.textPrimary)
                            .background(index == step ? Theme.Palette.accent : Theme.Palette.surface, in: Capsule())
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(index == step ? .isSelected : [])
                }
            }
        }
    }

    private func guide(_ plan: WeekPlanScreen) -> some View {
        let name = plan.navigator?.name ?? "Navigator"
        let line: String = switch step {
        case 0: "Let's look back at the week first."
        case 1: "Pick one or two goals to lead the week. Their work comes up first on the Bridge."
        case 2: plan.blocks.isEmpty ? "No suggested blocks yet. I can find some." : "Here are the blocks I'd suggest. Accept, move or skip each."
        case 3: "Here's what's coming up."
        default: plan.plan.lockedAt == nil ? "That's the week. Lock it in?" : "It's locked in. Have a good week."
        }
        return HStack(alignment: .top, spacing: Theme.Space.s) {
            Image(systemName: "location.north.circle.fill").font(Theme.Font.heading).foregroundStyle(Theme.Palette.accent)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                Text(line).font(Theme.Font.body).fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }

    // 1. Look back

    @ViewBuilder private func lookBack(_ plan: WeekPlanScreen) -> some View {
        let back = plan.lookBack
        Card {
            SectionTitle(text: back.winCount == 0 ? "Wins" : "Wins · \(back.winCount)")
            if back.wins.isEmpty {
                Text("None logged this week. Some weeks are like that.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(back.wins) { win in
                Label(win.title, systemImage: win.symbol).font(Theme.Font.body)
            }
            if back.winCount > back.wins.count {
                Text("and \(back.winCount - back.wins.count) more").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
        Card {
            SectionTitle(text: "What slipped")
            if back.slipped.isEmpty {
                Text("Nothing. Nicely done.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(back.slipped) { row in
                VStack(alignment: .leading, spacing: 2) {
                    Text(row.title).font(Theme.Font.body)
                    Text([row.detail ?? "", "due \(Self.dayLabel(row.due))"].filter { !$0.isEmpty }.joined(separator: " · "))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
            if back.slippedCount > back.slipped.count {
                Text("and \(back.slippedCount - back.slipped.count) more").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
        Card {
            SectionTitle(text: "How did the week feel?")
            HStack(spacing: Theme.Space.s) {
                ForEach(1...5, id: \.self) { level in
                    let chosen = plan.plan.energy == level
                    Button { setEnergy(chosen ? nil : level, plan) } label: {
                        VStack(spacing: 2) {
                            Image(systemName: Self.energySymbol(level)).font(Theme.Font.heading)
                            Text(Self.energyWord(level)).font(Theme.Font.caption).lineLimit(1).minimumScaleFactor(0.7)
                        }
                        .frame(maxWidth: .infinity, minHeight: 56)
                        .foregroundStyle(chosen ? Theme.Palette.background : Theme.Palette.textPrimary)
                        .background(chosen ? Theme.Palette.accent : Theme.Palette.surface,
                                    in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Energy \(level) of 5, \(Self.energyWord(level))")
                    .accessibilityAddTraits(chosen ? .isSelected : [])
                }
            }
        }
    }

    // 2. Focus

    @ViewBuilder private func focus(_ plan: WeekPlanScreen) -> some View {
        Card {
            SectionTitle(text: "This week's focus")
            if plan.goals.isEmpty {
                Text("No active goals yet. Once there are some, pick one or two here.").foregroundStyle(Theme.Palette.textSecondary)
            }
            ForEach(plan.goals) { goal in
                let on = plan.plan.focusGoalIds.contains(goal.id)
                let full = !on && plan.plan.focusGoalIds.count >= 2
                Button { toggleFocus(goal.id, plan) } label: {
                    HStack(alignment: .top, spacing: Theme.Space.s) {
                        Image(systemName: on ? "checkmark.circle.fill" : "circle")
                            .foregroundStyle(on ? Theme.Palette.accent : Theme.Palette.textFaint)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(goal.title).font(Theme.Font.bodyStrong).fixedSize(horizontal: false, vertical: true)
                            if let why = goal.why, !why.isEmpty {
                                Text(why).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                            }
                        }
                        Spacer(minLength: 0)
                    }
                    .contentShape(Rectangle())
                    .opacity(full ? 0.45 : 1)
                }
                .buttonStyle(.plain)
                .disabled(full)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
            if plan.plan.focusGoalIds.count >= 2 {
                Text("Two is the most. Untick one to swap.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    // 3. Blocks

    @ViewBuilder private func blocks(_ plan: WeekPlanScreen) -> some View {
        Card {
            SectionTitle(text: "Suggested blocks")
            if plan.blocks.isEmpty {
                Text("Nothing waiting for this week.").foregroundStyle(Theme.Palette.textSecondary)
                Button { Task { await suggest() } } label: {
                    Label(suggesting ? "Finding time…" : "Suggest blocks", systemImage: "sparkles").font(Theme.Font.bodyStrong)
                        .foregroundStyle(Theme.Palette.accent)
                }
                .buttonStyle(.plain)
                .disabled(suggesting)
            }
            ForEach(plan.blocks) { block in
                Button { openBlock = block } label: {
                    HStack(alignment: .top, spacing: Theme.Space.s) {
                        Image(systemName: "sparkles").foregroundStyle(Theme.Palette.accent)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(block.title).font(Theme.Font.bodyStrong).fixedSize(horizontal: false, vertical: true)
                            Text("\(NavCalendar.format(block.startAt, "EEE d MMM")) · \(NavCalendar.span(block.startAt, block.endAt))")
                                .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        }
                        Spacer(minLength: 0)
                        Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            if let note {
                Text(note).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
    }

    // 4. Coming up

    @ViewBuilder private func comingUp(_ plan: WeekPlanScreen) -> some View {
        let days = Dictionary(grouping: plan.comingUp, by: \.date)
        if plan.comingUp.isEmpty {
            Card { Text("A clear week. Nothing booked or due.").foregroundStyle(Theme.Palette.textSecondary) }
        }
        ForEach(days.keys.sorted(), id: \.self) { day in
            Card {
                SectionTitle(text: Self.dayLabel(day, long: true))
                ForEach(days[day] ?? []) { row in
                    Label {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(row.title).font(Theme.Font.body).fixedSize(horizontal: false, vertical: true)
                            let detail = [row.at.map(NavCalendar.time) ?? "", row.detail ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
                            if !detail.isEmpty {
                                Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                            }
                        }
                    } icon: {
                        Image(systemName: row.symbol).foregroundStyle(Theme.Palette.accent)
                    }
                }
            }
        }
        if !plan.scout.isEmpty {
            Card {
                SectionTitle(text: "The Scout's picks")
                ForEach(plan.scout.indices, id: \.self) { index in
                    let pick = plan.scout[index]
                    VStack(alignment: .leading, spacing: 2) {
                        Text(pick.title).font(Theme.Font.body).fixedSize(horizontal: false, vertical: true)
                        let detail = [pick.closesThisWeek ? "Closes this week" : "", pick.detail ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
                        if !detail.isEmpty {
                            Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                        }
                    }
                }
            }
        }
    }

    // 5. Lock in

    @ViewBuilder private func lockIn(_ plan: WeekPlanScreen) -> some View {
        let titles = plan.goals.filter { plan.plan.focusGoalIds.contains($0.id) }.map(\.title)
        Card {
            SectionTitle(text: plan.label)
            Label(titles.isEmpty ? "No focus picked" : "Focus: " + titles.joined(separator: " · "), systemImage: "scope")
            Label(plan.blocks.isEmpty ? "No blocks waiting" : "\(plan.blocks.count) suggested \(plan.blocks.count == 1 ? "block" : "blocks") still waiting",
                  systemImage: "sparkles")
            Label("\(plan.comingUp.count) coming up", systemImage: "calendar")
            if let energy = plan.plan.energy {
                Label("Last week felt \(Self.energyWord(energy).lowercased())", systemImage: Self.energySymbol(energy))
            }
        }
        .font(Theme.Font.body)
        if let locked = plan.plan.lockedAt {
            Label("Locked in \(NavCalendar.format(locked, "EEE h:mm a").lowercased())", systemImage: "checkmark.seal.fill")
                .font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.success)
                .frame(maxWidth: .infinity)
        } else {
            Button { lock(plan) } label: {
                Label("Lock it in", systemImage: "lock.fill").font(Theme.Font.bodyStrong)
                    .frame(maxWidth: .infinity).padding(.vertical, 12)
                    .foregroundStyle(Theme.Palette.background)
                    .background(Theme.Palette.accent, in: Capsule())
            }
            .buttonStyle(.plain)
        }
    }

    // MARK: Actions (shown at once, then queued)

    private func setEnergy(_ level: Int?, _ plan: WeekPlanScreen) {
        loader.update { $0.plan.energy = level }
        Task { await app.saveWeekPlan(WeekPlanChange(weekStart: plan.weekStart, energy: level, clearEnergy: level == nil)) }
    }

    private func toggleFocus(_ id: Int, _ plan: WeekPlanScreen) {
        var ids = plan.plan.focusGoalIds
        if let index = ids.firstIndex(of: id) { ids.remove(at: index) } else if ids.count < 2 { ids.append(id) } else { return }
        UISelectionFeedbackGenerator().selectionChanged()
        withAnimation(.snappy) { loader.update { $0.plan.focusGoalIds = ids } }
        Task { await app.saveWeekPlan(WeekPlanChange(weekStart: plan.weekStart, focusGoalIds: ids)) }
    }

    private func answer(_ block: GhostBlock, accept: Bool) {
        openBlock = nil
        withAnimation(.snappy) { loader.update { $0.blocks.removeAll { $0.id == block.id } } }
        Task { await app.answerBlock(block.id, accept: accept) }
    }

    private func move(_ block: GhostBlock, to start: Date) {
        openBlock = nil
        let length = block.endAt.timeIntervalSince(block.startAt)
        loader.update { screen in
            guard let index = screen.blocks.firstIndex(where: { $0.id == block.id }) else { return }
            screen.blocks[index].startAt = start
            screen.blocks[index].endAt = start.addingTimeInterval(length)
            screen.blocks.sort { $0.startAt < $1.startAt }
        }
        Task { await app.moveBlock(block.id, to: start) }
    }

    private func suggest() async {
        suggesting = true
        defer { suggesting = false }
        do {
            let result = try await app.suggestBlocks()
            note = result.created == 0 ? "No free time found for more blocks this week." : nil
            await loader.refresh(using: app)
        } catch {
            note = (error as? APIError)?.message ?? "Couldn't reach the ship."
        }
    }

    private func lock(_ plan: WeekPlanScreen) {
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        withAnimation(.snappy) { loader.update { $0.plan.lockedAt = .now } }
        Task { await app.lockWeekPlan(plan.weekStart) }
    }

    // MARK: Words

    static func energyWord(_ level: Int) -> String {
        ["Drained", "Low", "OK", "Good", "Great"][max(0, min(4, level - 1))]
    }

    static func energySymbol(_ level: Int) -> String {
        ["battery.0percent", "battery.25percent", "battery.50percent", "battery.75percent", "battery.100percent"][max(0, min(4, level - 1))]
    }

    static func dayLabel(_ key: String, long: Bool = false) -> String {
        guard let date = NavCalendar.date(key) else { return key }
        return NavCalendar.format(date, long ? "EEEE d MMMM" : "EEE d MMM")
    }
}
