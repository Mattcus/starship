import SwiftUI

/// Marcus's channels: add, rename, reorder, pause or remove them here, with no app update.
/// Removing hides a channel; its past posts keep their history, and it can be brought back.
struct ChannelsView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<CommsScreen>(key: "comms", path: "api/v2/comms")
    @State private var editing: ChannelDraft?

    var body: some View {
        List {
            if let screen = loader.value {
                Section {
                    ForEach(screen.channels) { channel in
                        Button { editing = ChannelDraft(channel) } label: { row(channel) }
                            .disabled(channel.id < 0)
                    }
                    .onMove(perform: move)
                } footer: {
                    Text("Drag to reorder. Tap one to rename it, change how often you'd like to post, pause it or remove it.")
                }
                if !screen.removed.isEmpty {
                    Section("Removed") {
                        ForEach(screen.removed) { channel in
                            HStack {
                                Text(channel.name).foregroundStyle(Theme.Palette.textSecondary)
                                Spacer()
                                Button("Bring back") { bringBack(channel) }.foregroundStyle(Theme.Palette.accent)
                            }
                        }
                    }
                }
            } else if let message = loader.errorMessage {
                Text(message).foregroundStyle(Theme.Palette.textSecondary)
            } else {
                ProgressView().tint(Theme.Palette.accent)
            }
        }
        .scrollContentBackground(.hidden)
        .background(Theme.Palette.background.ignoresSafeArea())
        .navigationTitle("Channels")
        .toolbarTitleDisplayMode(.inline)
        .toolbar {
            Button("Add", systemImage: "plus") { editing = ChannelDraft() }
        }
        .sheet(item: $editing) { draft in
            ChannelSheet(draft: draft) { saved in save(saved) } remove: { remove(draft) }
        }
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    private func row(_ channel: CommsChannel) -> some View {
        HStack(spacing: Theme.Space.s) {
            Image(systemName: Comms.kindSymbol(channel.kind)).foregroundStyle(Theme.Palette.accent).frame(width: 24)
            VStack(alignment: .leading, spacing: 1) {
                Text(channel.name).foregroundStyle(Theme.Palette.textPrimary)
                Text("\(Comms.side(channel.side)) · \(channel.status == "paused" ? "Paused" : channel.cadenceLabel)")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            Spacer()
            Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.Palette.textFaint)
        }
        .opacity(channel.status == "paused" ? 0.55 : 1)
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func move(_ source: IndexSet, _ destination: Int) {
        guard var rows = loader.value?.channels else { return }
        rows.move(fromOffsets: source, toOffset: destination)
        loader.update { $0.channels = rows }
        Task { await app.orderChannels(rows.map(\.id)); await settle() }
    }

    private func save(_ draft: ChannelDraft) {
        if let id = draft.id {
            loader.update { screen in
                if let index = screen.channels.firstIndex(where: { $0.id == id }) {
                    screen.channels[index].name = draft.name
                    screen.channels[index].kind = draft.kind
                    screen.channels[index].side = draft.side
                    screen.channels[index].cadence = draft.cadence
                    screen.channels[index].cadenceLabel = Comms.label(draft.cadence, in: Comms.cadences)
                    screen.channels[index].link = draft.link
                    screen.channels[index].status = draft.paused ? "paused" : "active"
                }
            }
            Task {
                await app.editChannel(id, ChannelEdit(name: draft.name, kind: draft.kind, side: draft.side, link: draft.link,
                                                      cadence: draft.cadence, status: draft.paused ? "paused" : "active"))
                await settle()
            }
        } else {
            let new = NewChannel(name: draft.name, kind: draft.kind, side: draft.side, link: draft.link, cadence: draft.cadence)
            loader.update { screen in
                screen.channels.append(CommsChannel(id: AppModel.localId(), name: new.name, kind: new.kind, side: new.side, link: new.link,
                                                    cadence: new.cadence, cadenceLabel: Comms.label(new.cadence, in: Comms.cadences),
                                                    status: "active", position: screen.channels.count, postedThisWeek: 0,
                                                    plannedThisWeek: 0, perWeek: nil, lastPostedOn: nil))
            }
            Task { await app.addChannel(new); await settle() }
        }
    }

    private func remove(_ draft: ChannelDraft) {
        guard let id = draft.id else { return }
        loader.update { screen in
            if let index = screen.channels.firstIndex(where: { $0.id == id }) {
                screen.removed.append(RemovedChannel(id: id, name: screen.channels[index].name))
                screen.channels.remove(at: index)
            }
        }
        Task { await app.editChannel(id, ChannelEdit(status: "removed")); await settle() }
    }

    private func bringBack(_ channel: RemovedChannel) {
        loader.update { $0.removed.removeAll { $0.id == channel.id } }
        Task { await app.editChannel(channel.id, ChannelEdit(status: "active")); await settle() }
    }
}

/// A channel being added or changed.
struct ChannelDraft: Identifiable {
    var id: Int?
    var name = ""
    var kind = "social"
    var side = "personal"
    var link = ""
    var cadence = ""
    var paused = false

    init() {}

    init(_ channel: CommsChannel) {
        id = channel.id
        name = channel.name
        kind = channel.kind
        side = channel.side
        link = channel.link
        cadence = channel.cadence
        paused = channel.status == "paused"
    }

    var sheetId: String { id.map(String.init) ?? "new" }
}

private struct ChannelSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var draft: ChannelDraft
    var save: (ChannelDraft) -> Void
    var remove: () -> Void
    @State private var confirmRemove = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Name, e.g. Instagram", text: $draft.name)
                    Picker("Kind", selection: $draft.kind) { ForEach(Comms.kinds, id: \.key) { Text($0.label).tag($0.key) } }
                    Picker("Posting as", selection: $draft.side) { ForEach(Comms.sides, id: \.key) { Text($0.label).tag($0.key) } }
                    Picker("How often", selection: $draft.cadence) { ForEach(Comms.cadences, id: \.key) { Text($0.label).tag($0.key) } }
                    TextField("Link (optional)", text: $draft.link)
                        .textContentType(.URL).keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                } footer: {
                    Text("How often is a gentle target, never a nag.")
                }
                if draft.id != nil {
                    Section {
                        Toggle("Paused", isOn: $draft.paused)
                    } footer: {
                        Text("A paused channel stays on the list but isn't offered when you plan a post.")
                    }
                    Section {
                        Button("Remove channel", role: .destructive) { confirmRemove = true }
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.Palette.background)
            .navigationTitle(draft.id == nil ? "New channel" : draft.name)
            .toolbarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button(draft.id == nil ? "Add" : "Save") {
                        draft.name = draft.name.trimmingCharacters(in: .whitespacesAndNewlines)
                        draft.link = draft.link.trimmingCharacters(in: .whitespacesAndNewlines)
                        save(draft)
                        dismiss()
                    }
                    .disabled(draft.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .confirmationDialog("Remove \(draft.name)?", isPresented: $confirmRemove, titleVisibility: .visible) {
                Button("Remove", role: .destructive) { remove(); dismiss() }
            } message: {
                Text("It's hidden, not deleted. Its past posts keep their history, and you can bring it back.")
            }
        }
    }
}
