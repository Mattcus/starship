import SwiftUI

/// One conversation: a crew member or the whole crew. Typing works offline; replies come when the ship is reachable.
/// When a crew member proposes a change, Marcus approves or declines it right in the thread.
struct ChatView: View {
    @Environment(AppModel.self) private var app
    let key: String
    @State private var loader: ScreenLoader<ChatPage>
    @State private var draft = ""
    @FocusState private var typing: Bool

    init(key: String) {
        self.key = key
        _loader = State(initialValue: ScreenLoader<ChatPage>(key: "chat-\(key)", path: "api/v2/chat/\(key)"))
    }

    private var pending: [String] { app.pendingChat(key) }

    var body: some View {
        ScrollViewReader { reader in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: Theme.Space.s) {
                    OfflineBanner()
                    if let page = loader.value {
                        ForEach(page.messages) { line in
                            bubble(line).id(line.id)
                        }
                    } else if let message = loader.errorMessage {
                        Card { Text(message).foregroundStyle(Theme.Palette.textSecondary) }
                    }
                    ForEach(Array(pending.enumerated()), id: \.offset) { _, text in
                        mine(text, waiting: true)
                    }
                    if !pending.isEmpty && !app.isOffline {
                        Label("\(title) is replying…", systemImage: "ellipsis.bubble")
                            .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint)
                    }
                    Color.clear.frame(height: 1).id("end")
                }
                .padding(Theme.Space.m)
            }
            .onChange(of: loader.value?.messages.count) { reader.scrollTo("end", anchor: .bottom) }
            .onChange(of: pending.count) { reader.scrollTo("end", anchor: .bottom) }
            .onAppear { reader.scrollTo("end", anchor: .bottom) }
        }
        .safeAreaInset(edge: .bottom) { composer }
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle(title)
        .toolbarTitleDisplayMode(.inline)
        .toolbar {
            if let crewId = Int(key) {
                NavigationLink(value: LookRoute.value(crewId)) { Image(systemName: "paintbrush.pointed") }
                    .accessibilityLabel("Change \(title)'s look")
            }
        }
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    private var title: String {
        if key == "main" { return "Everyone" }
        return loader.value?.name ?? loader.value?.messages.last { !$0.isMine }?.speaker ?? "Crew"
    }

    // MARK: Bubbles

    @ViewBuilder private func bubble(_ line: ChatLine) -> some View {
        if line.isMine {
            mine(line.content, waiting: false)
        } else {
            VStack(alignment: .leading, spacing: Theme.Space.xs) {
                Text(line.speaker).font(Theme.Font.caption).foregroundStyle(Theme.Palette.accent)
                Text(line.content)
                    .font(Theme.Font.body)
                    .textSelection(.enabled)
                    .padding(12)
                    .background(Theme.Palette.surface, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                if let approval = line.approval {
                    proposal(approval, messageId: line.id)
                }
            }
            .frame(maxWidth: 320, alignment: .leading)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func mine(_ text: String, waiting: Bool) -> some View {
        HStack(spacing: Theme.Space.xs) {
            if waiting { Image(systemName: "clock").font(Theme.Font.caption).foregroundStyle(Theme.Palette.textFaint) }
            Text(text)
                .font(Theme.Font.body)
                .foregroundStyle(Theme.Palette.background)
                .padding(12)
                .background(Theme.Palette.accent.opacity(waiting ? 0.6 : 1), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        }
        .frame(maxWidth: 320, alignment: .trailing)
        .frame(maxWidth: .infinity, alignment: .trailing)
    }

    private func proposal(_ approval: Proposal, messageId: Int) -> some View {
        VStack(alignment: .leading, spacing: Theme.Space.xs) {
            Label(approval.title ?? "A change", systemImage: "wand.and.stars").font(Theme.Font.bodyStrong)
            ForEach(approval.lines ?? [], id: \.self) { line in
                Text(line).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary).lineLimit(3)
            }
            if approval.pending {
                HStack(spacing: Theme.Space.s) {
                    Button { answer(messageId, true) } label: {
                        Label("Approve", systemImage: "checkmark").font(Theme.Font.caption)
                            .padding(.horizontal, 12).padding(.vertical, 7)
                            .foregroundStyle(Theme.Palette.background)
                            .background(Theme.Palette.success, in: Capsule())
                    }
                    Button { answer(messageId, false) } label: {
                        Label("Decline", systemImage: "xmark").font(Theme.Font.caption)
                            .padding(.horizontal, 12).padding(.vertical, 7)
                            .background(Theme.Palette.surfaceRaised, in: Capsule())
                    }
                }
                .buttonStyle(.plain)
            } else {
                Label(approval.status == "approved" ? "Approved" : "Declined",
                      systemImage: approval.status == "approved" ? "checkmark.seal.fill" : "xmark.circle")
                    .font(Theme.Font.caption)
                    .foregroundStyle(approval.status == "approved" ? Theme.Palette.success : Theme.Palette.textFaint)
            }
        }
        .padding(12)
        .background(Theme.Palette.surfaceRaised.opacity(0.7), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Theme.Palette.displayEdge, lineWidth: 1))
    }

    private func answer(_ messageId: Int, _ approved: Bool) {
        loader.update { page in
            if let index = page.messages.firstIndex(where: { $0.id == messageId }), let old = page.messages[index].approval {
                page.messages[index].approval = Proposal(tool: old.tool, title: old.title, lines: old.lines,
                                                         status: approved ? "approved" : "rejected", pending: false)
            }
        }
        Task {
            await app.answerProposal(messageId, in: key, approved: approved)
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }

    // MARK: Composer

    private var composer: some View {
        HStack(alignment: .bottom, spacing: Theme.Space.s) {
            TextField(key == "main" ? "Tell the crew anything…" : "Message…", text: $draft, axis: .vertical)
                .lineLimit(1...6)
                .focused($typing)
                .font(Theme.Font.body)
                .padding(.horizontal, 14).padding(.vertical, 10)
                .background(Theme.Palette.surface, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
            Button(action: send) {
                Image(systemName: "arrow.up.circle.fill").font(.system(size: 34))
                    .foregroundStyle(draft.trimmingCharacters(in: .whitespaces).isEmpty ? Theme.Palette.textFaint : Theme.Palette.accent)
            }
            .disabled(draft.trimmingCharacters(in: .whitespaces).isEmpty)
            .accessibilityLabel("Send")
        }
        .padding(.horizontal, Theme.Space.m).padding(.vertical, Theme.Space.s)
        .background(.ultraThinMaterial)
    }

    private func send() {
        let text = draft
        draft = ""
        Task {
            await app.sendChat(text, to: key)
            if app.pendingWrites == 0 { await loader.refresh(using: app) }
        }
    }
}
