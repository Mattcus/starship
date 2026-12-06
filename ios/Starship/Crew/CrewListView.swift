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
                    let aboard = rows.filter { $0.member?.active != false }  // stood-down crew keep their chats on the ship, out of sight
                    looks(aboard.compactMap(\.member))
                    ForEach(aboard) { row in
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
        .onAppear { if loader.value != nil { Task { await loader.refresh(using: app) } } }  // back from a rename or a new hire
        .refreshable { await loader.refresh(using: app) }
    }

    /// Everyone aboard, however many there are; tap someone to change their name or look.
    @ViewBuilder private func looks(_ crew: [CrewInfo]) -> some View {
        if !crew.isEmpty {
            Card {
                SectionTitle(text: "The crew")
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 76), spacing: Theme.Space.s, alignment: .top)],
                          spacing: Theme.Space.m) {
                    ForEach(crew, id: \.id) { member in
                        NavigationLink(value: LookRoute.value(member.id)) {
                            VStack(spacing: 4) {
                                CrewBubble(crew: member, size: 64)
                                Text(LookBook.shared.name(for: member)).font(Theme.Font.caption)
                                    .foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
                                Text(member.role).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                                    .lineLimit(2).multilineTextAlignment(.center)
                            }
                            .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("\(LookBook.shared.name(for: member)), \(member.role). Change name or look")
                    }
                }
                Text("Tap someone to change their name or look.").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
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
                        Text(row.key == "main" ? "Everyone" : row.member.map { LookBook.shared.name(for: $0) } ?? row.title).font(Theme.Font.bodyStrong)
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
