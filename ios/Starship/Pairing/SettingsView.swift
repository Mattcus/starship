import SwiftUI

/// App-wide things only (settings for each room live in the room): the server, and the paired devices.
struct SettingsView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var devices: [PairedDevice] = []
    @State private var errorMessage: String?
    @State private var confirmRevoke: PairedDevice?

    var body: some View {
        NavigationStack {
            List {
                Section("Ship") {
                    LabeledContent("Server", value: app.serverAddress)
                    if app.pendingWrites > 0 {
                        LabeledContent("Waiting to sync", value: "\(app.pendingWrites)")
                    }
                    Button("Pair again or change server") {
                        dismiss()
                        app.unpair()
                    }
                }
                Section {
                    if let errorMessage {
                        Text(errorMessage).foregroundStyle(Theme.Palette.textSecondary)
                    }
                    ForEach(devices) { device in
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(device.name + (device.thisDevice ? " (this iPhone)" : ""))
                                Text(device.revoked ? "Revoked" : "Last seen \((device.lastSeenAt ?? device.createdAt).formatted(.relative(presentation: .named)))")
                                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
                            }
                            Spacer()
                            if !device.revoked {
                                Button("Revoke", role: .destructive) { confirmRevoke = device }
                                    .buttonStyle(.borderless)
                            }
                        }
                    }
                } header: {
                    Text("Paired devices")
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .task { await load() }
            .refreshable { await load() }
            .confirmationDialog("Revoke \(confirmRevoke?.name ?? "")?", isPresented: Binding(get: { confirmRevoke != nil }, set: { if !$0 { confirmRevoke = nil } }), titleVisibility: .visible) {
                Button("Revoke", role: .destructive) {
                    guard let device = confirmRevoke else { return }
                    Task {
                        do { try await app.revoke(device) } catch { errorMessage = (error as? APIError)?.message }
                        if !device.thisDevice { await load() } else { dismiss() }
                    }
                }
            } message: {
                Text(confirmRevoke?.thisDevice == true ? "This iPhone will need pairing again with the app password." : "That device won't be able to reach the ship any more.")
            }
        }
    }

    private func load() async {
        do {
            devices = try await app.devices()
            errorMessage = nil
        } catch let error as APIError {
            errorMessage = error.message
        } catch {
            errorMessage = APIError.badResponse.message
        }
    }
}
