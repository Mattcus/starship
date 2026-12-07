import SwiftUI

/// Settings › Quietened on the Bridge: kinds of suggestion "Not relevant" switched off on a kind of day, each with
/// "Bring back". Hidden when there are none.
struct QuietenedSection: View {
    @Environment(AppModel.self) private var app
    /// Loaded by Settings: an empty Group never appears, so a .task here would never run.
    @Binding var kinds: [QuietenedKind]
    @State private var message: String?

    var body: some View {
        Group {
            if !kinds.isEmpty || message != nil {
                Section {
                    ForEach(kinds) { kind in
                        HStack {
                            Text(kind.label)
                            Spacer()
                            Button("Bring back") { Task { await bringBack(kind) } }
                                .buttonStyle(.borderless)
                                .foregroundStyle(Theme.Palette.accent)
                        }
                    }
                    if let message {
                        Text(message).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
                    }
                } header: {
                    Text("Quietened on the Bridge")
                } footer: {
                    Text("Saying \u{201C}Not relevant\u{201D} three times on the same kind of day stops that kind of suggestion on that kind of day.")
                }
            }
        }
    }

    private func bringBack(_ kind: QuietenedKind) async {
        do {
            let left = try await app.bringBack(kind)
            withAnimation(.snappy) { kinds = left; message = nil }
        } catch {
            message = (error as? APIError)?.message ?? "Couldn't reach the ship."
        }
    }
}
