import SwiftUI

/// Marcus's income streams: add, fill in, reorder, pause or remove them here, the Day Job included.
/// Removing hides a stream; its payments keep their history, and it can be brought back.
struct StreamsView: View {
    @Environment(AppModel.self) private var app
    @State private var loader = ScreenLoader<VaultScreen>(key: "vault", path: "api/v2/vault")
    @State private var editing: StreamDraft?
    @State private var adding = false

    var body: some View {
        List {
            if let screen = loader.value {
                Section {
                    ForEach(screen.streams) { stream in
                        Button { editing = StreamDraft(stream) } label: { StreamRow(stream: stream) }
                            .disabled(stream.id < 0)
                    }
                    .onMove(perform: move)
                } footer: {
                    Text("Drag to reorder. Tap one to fill in what you expect each month, change it, pause it or remove it.")
                }
                if !screen.removed.isEmpty {
                    Section("Removed") {
                        ForEach(screen.removed) { stream in
                            HStack {
                                Text(stream.name).foregroundStyle(Theme.Palette.textSecondary)
                                Spacer()
                                Button("Bring back") { bringBack(stream) }.foregroundStyle(Theme.Palette.accent)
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
        .navigationTitle("Income streams")
        .toolbarTitleDisplayMode(.inline)
        .toolbar {
            Button("Add", systemImage: "plus") { adding = true }
        }
        .sheet(item: $editing) { draft in
            StreamSheet(draft: draft) { saved in save(saved) } remove: { remove(draft) }
        }
        .sheet(isPresented: $adding) {
            StreamSheet(draft: StreamDraft()) { saved in add(saved) } remove: {}
        }
        .task { await loader.load(using: app) }
        .refreshable { await loader.refresh(using: app) }
    }

    private func settle() async {
        if app.pendingWrites == 0 { await loader.refresh(using: app) }
    }

    private func move(_ source: IndexSet, _ destination: Int) {
        guard var rows = loader.value?.streams else { return }
        rows.move(fromOffsets: source, toOffset: destination)
        loader.update { $0.streams = rows }
        Task { await app.orderStreams(rows.map(\.id)); await settle() }
    }

    private func save(_ draft: StreamDraft) {
        guard let id = draft.id else { return }
        let edit = draft.edit
        loader.update { $0.apply(edit, to: id) }
        Task { await app.editStream(id, edit); await settle() }
    }

    private func add(_ draft: StreamDraft) {
        let new = draft.new
        loader.update { screen in
            screen.streams.append(IncomeStreamRow(id: AppModel.localId(), name: new.name, kind: new.kind, kindLabel: Vault.label(new.kind, in: Vault.kinds),
                                                  track: new.track, expectedMonthlyCents: new.expectedMonthlyCents, rateCents: new.rateCents,
                                                  note: new.note, status: "active", position: screen.streams.count,
                                                  logsPayments: new.track != "day_job", thisMonthCents: 0, yearCents: 0, lastReceivedOn: nil))
        }
        Task { await app.addStream(new); await settle() }
    }

    private func remove(_ draft: StreamDraft) {
        guard let id = draft.id else { return }
        let edit = StreamEdit(status: "removed")
        loader.update { $0.apply(edit, to: id) }
        Task { await app.editStream(id, edit); await settle() }
    }

    private func bringBack(_ stream: RemovedStream) {
        loader.update { $0.removed.removeAll { $0.id == stream.id } }
        Task { await app.editStream(stream.id, StreamEdit(status: "active")); await settle() }
    }
}
