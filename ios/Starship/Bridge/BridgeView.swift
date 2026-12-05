import SwiftUI

/// The Bridge: next action, free time, today's commitments, goal highlights and crew notes, from /api/v2/bridge.
struct BridgeView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<BridgeResponse>(key: "bridge", path: "api/v2/bridge")

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let bridge = loader.value {
                    BridgeContent(bridge: bridge) { option in
                        Task { await setDayType(option, date: bridge.context?.date ?? bridge.date) }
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
        .navigationTitle("Bridge")
        .toolbarTitleDisplayMode(.large)
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    /// Shows the choice at once, sends it (or queues it if offline), then reloads so every panel re-plans.
    private func setDayType(_ option: DayOverrideOption?, date: String) async {
        loader.update { $0.context?.choose(option) }
        await app.setDayType(option?.key, for: date)
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }
}

struct BridgeContent: View {
    let bridge: BridgeResponse
    var chooseDayType: (DayOverrideOption?) -> Void = { _ in }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Space.m) {
            if let context = bridge.context, context.isToday() {
                DayCard(context: context, choose: chooseDayType)
            }

            Card(tint: Theme.Palette.surfaceRaised) {
                SectionTitle(text: bridge.now.headline)
                if let primary = bridge.now.primary {
                    nowRow(primary, prominent: true)
                } else {
                    Text("Nothing pressing. Enjoy it.").font(Theme.Font.heading)
                }
                if let secondary = bridge.now.secondary {
                    Divider().overlay(Theme.Palette.textFaint)
                    nowRow(secondary, prominent: false)
                }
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

            if !bridge.goals.isEmpty {
                Card {
                    SectionTitle(text: "Goals")
                    ForEach(bridge.goals) { goal in
                        VStack(alignment: .leading, spacing: Theme.Space.xs) {
                            Text(goal.title).font(Theme.Font.bodyStrong)
                            if let percent = goal.progressPercent {
                                ProgressView(value: Double(percent), total: 100).tint(Theme.Palette.accent)
                            }
                        }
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
                            CrewBubble(crew: item.member, size: 28)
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
