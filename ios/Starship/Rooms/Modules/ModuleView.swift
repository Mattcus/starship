import SwiftUI

enum ModuleTitle {
    static func of(_ module: RoomModule) -> String {
        switch module {
        case .bridge: "Bridge"
        case .quests: "Quests"
        case .missions: "Missions"
        case .events: "Calendar"
        case .money: "Money tally"
        case .opportunities: "Opportunities"
        case .setup: "Set up"
        }
    }
}

/// One module card inside a room. Each shows a short summary first.
struct ModuleView: View {
    @Environment(AppModel.self) private var app
    let module: RoomModule
    let tint: Color
    let onTick: (Int) -> Void

    var body: some View {
        switch module {
        case .bridge(let bridge):
            BridgeContent(bridge: bridge)
        case .quests(let quests):
            Card {
                SectionTitle(text: "Quests")
                if quests.isEmpty { empty("No quests on the go.") }
                ForEach(quests) { quest in
                    NavigationLink(value: ProjectRoute.value(for: quest.id)) {
                        VStack(alignment: .leading, spacing: Theme.Space.xs) {
                            HStack {
                                Text(quest.title).font(Theme.Font.bodyStrong).foregroundStyle(Theme.Palette.textPrimary)
                                if quest.questType == "main" {
                                    Text("MAIN").font(Theme.Font.badge).foregroundStyle(tint)
                                }
                                Spacer()
                                if let open = quest.missionsOpen { Text("\(open) open").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint) }
                                Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
                            }
                            ProgressView(value: Double(quest.progressInside ?? 0), total: 100).tint(tint)
                        }
                        .padding(.vertical, Theme.Space.xs)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
        case .missions(let missions):
            Card {
                SectionTitle(text: "Missions")
                if missions.isEmpty { empty("Every mission is done.") }
                ForEach(missions) { mission in
                    let done = mission.status == "done" || app.pendingMissionIds.contains(mission.id)
                    HStack(alignment: .top, spacing: Theme.Space.m) {
                        Button {
                            if !done {
                                UINotificationFeedbackGenerator().notificationOccurred(.success)
                                onTick(mission.id)
                            }
                        } label: {
                            Image(systemName: done ? "checkmark.circle.fill" : "circle")
                                .font(.system(size: 26))
                                .foregroundStyle(done ? Theme.Palette.success : Theme.Palette.textSecondary)
                                .contentTransition(.symbolEffect(.replace))
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(done ? "\(mission.title), done" : "Tick \(mission.title)")
                        NavigationLink(value: ProjectRoute.value(for: mission.questId)) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(mission.title).font(Theme.Font.body).strikethrough(done)
                                    .foregroundStyle(done ? Theme.Palette.textFaint : Theme.Palette.textPrimary)
                                    .multilineTextAlignment(.leading)
                                Text([mission.questTitle, mission.dueDate.map { "due \($0)" }].compactMap { $0 }.joined(separator: " · "))
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                            }
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                    .animation(.smooth, value: done)
                }
            }
        case .events(let events):
            Card {
                SectionTitle(text: "Today")
                eventList(events.today, empty: "Nothing booked today.")
                SectionTitle(text: "Tomorrow").padding(.top, Theme.Space.s)
                eventList(events.tomorrow, empty: "Nothing booked tomorrow.")
            }
        case .money(let tally):
            Card {
                SectionTitle(text: "Money tally")
                Text(Self.money(tally.thisMonthCents)).font(Theme.Font.hero).foregroundStyle(tint)
                Text("in this month · \(Self.money(tally.averageCents)) a month on average").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                Text("\(Self.money(tally.totalCents)) over the last 12 months").font(Theme.Font.body)
                if let owed = tally.owed, owed.count > 0 {
                    Label("\(Self.money(owed.cents)) owed on \(owed.count) invoice\(owed.count == 1 ? "" : "s")", systemImage: "doc.text")
                        .foregroundStyle(owed.overdueCents > 0 ? Theme.Palette.warning : Theme.Palette.textSecondary)
                }
                ForEach((tally.byQuest ?? []).prefix(4), id: \.self) { row in
                    HStack {
                        Text(row.title).font(Theme.Font.caption)
                        Spacer()
                        Text(Self.money(row.yearCents ?? 0)).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                    }
                }
            }
        case .opportunities(let items):
            Card {
                SectionTitle(text: "Top opportunities")
                if items.isEmpty { empty("Nothing open right now.") }
                ForEach(items) { item in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(item.title).font(Theme.Font.bodyStrong)
                        Text([item.organisation, item.stage, item.deadline.map { "due \($0)" }].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                        if let next = item.nextAction, !next.isEmpty {
                            Text(next).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).lineLimit(2)
                        }
                    }
                    .padding(.vertical, Theme.Space.xs)
                }
            }
        case .setup(let setup):
            Card {
                Image(systemName: "wrench.and.screwdriver.fill").font(.system(size: 28)).foregroundStyle(tint)
                Text(setup.title).font(Theme.Font.heading)
                Text(setup.detail).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
    }

    private func empty(_ text: String) -> some View {
        Text(text).font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary)
    }

    @ViewBuilder
    private func eventList(_ events: [CalendarItem], empty text: String) -> some View {
        if events.isEmpty { empty(text) }
        ForEach(events) { event in
            HStack(spacing: Theme.Space.m) {
                RoundedRectangle(cornerRadius: 2).fill(Color(hex: event.color, fallback: tint)).frame(width: 4, height: 34)
                VStack(alignment: .leading, spacing: 2) {
                    Text(event.title).font(Theme.Font.body)
                    Text(event.allDay ? "All day" : "\(event.startAt.formatted(date: .omitted, time: .shortened)) – \(event.endAt.formatted(date: .omitted, time: .shortened))")
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                }
            }
        }
    }

    static func money(_ cents: Int) -> String {
        (Double(cents) / 100).formatted(.currency(code: "AUD").precision(.fractionLength(0)))
    }
}
