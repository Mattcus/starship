import SwiftUI

/// Everyone aboard: the group chat first, then each crew member with their unread count and last word.
struct CrewListView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<[CrewConversation]>(key: "crew", path: "api/v2/crew")

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                OfflineBanner()
                if let rows = loader.value {
                    looks(rows.compactMap(\.member))
                    ForEach(rows) { row in
                        NavigationLink(value: ChatRoute.value(for: row.key)) { conversationRow(row) }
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
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle("Crew")
        .toolbarTitleDisplayMode(.large)
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    /// Each crew member's bust; tap one to change their look.
    @ViewBuilder private func looks(_ crew: [CrewInfo]) -> some View {
        if !crew.isEmpty {
            Card {
                SectionTitle(text: "Looks")
                HStack(spacing: Theme.Space.l) {
                    ForEach(crew, id: \.id) { member in
                        NavigationLink(value: LookRoute.value(member.id)) {
                            VStack(spacing: 4) {
                                CrewBubble(crew: member, size: 64)
                                Text(member.name).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                            }
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Change \(member.name)'s look")
                    }
                    Spacer(minLength: 0)
                }
                Text("Tap someone to change how they look.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
            }
        }
    }

    private func conversationRow(_ row: CrewConversation) -> some View {
        Card {
            HStack(spacing: Theme.Space.m) {
                if row.key == "main" {
                    ZStack {
                        Circle().fill(Theme.Palette.surfaceRaised)
                        Image(systemName: "person.3.fill").font(.system(size: 18)).foregroundStyle(Theme.Palette.accent)
                    }
                    .frame(width: 48, height: 48)
                } else {
                    CrewBubble(crew: row.member, size: 48)
                }
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text(row.key == "main" ? "Everyone" : row.title).font(Theme.Font.bodyStrong)
                        if let role = row.member?.role {
                            Text(role).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint).lineLimit(1)
                        }
                    }
                    Text(row.lastMessage?.isEmpty == false ? row.lastMessage! : (row.key == "main" ? "Dump anything here; the crew files it." : "Say hello."))
                        .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(2)
                }
                Spacer(minLength: 0)
                Badge(count: row.unread)
            }
        }
    }
}

/// Chats live on the carousel's navigation stack as "chat:<key>"; "crew" is the list.
enum ChatRoute {
    static let list = "crew"
    static func value(for key: String) -> String { "chat:\(key)" }
    static func key(from value: String) -> String? { value.hasPrefix("chat:") ? String(value.dropFirst(5)) : nil }
}
