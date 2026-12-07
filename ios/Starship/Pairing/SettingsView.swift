import SwiftUI

/// App-wide things only (settings for each room live in the room): the ship and its status, AI spending, notifications,
/// backups, export, Apple Health and the paired devices.
struct SettingsView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var devices: [PairedDevice] = []
    @State private var errorMessage: String?
    @State private var confirmRevoke: PairedDevice?
    @State private var healthMessage: String?
    @State private var quietened: [QuietenedKind] = []
    @State private var screen = ScreenLoader<SettingsScreen>(key: "settings", path: "api/v2/settings")

    var body: some View {
        NavigationStack {
            List {
                Section("Ship") {
                    ShipStatusRow()
                    LabeledContent("Server", value: app.serverAddress)
                    if app.pendingWrites > 0 {
                        LabeledContent("Waiting to sync", value: "\(app.pendingWrites)")
                    }
                    Button("Pair again or change server") {
                        dismiss()
                        app.unpair()
                    }
                }
                AISpendingSection(spending: screen.value?.ai)
                NotificationBudgetSection(budget: screen.value?.notifications) { budget in
                    screen.update { $0.notifications = budget }
                }
                BackupsSection()
                ExportSection()
                QuietenedSection(kinds: $quietened)
                healthSection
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

    /// Apple Health: connect once, then daily totals go to the ship when the app opens.
    private var healthSection: some View {
        Section {
            if !HealthBridge.isAvailable {
                Text("Apple Health isn't on this device.").foregroundStyle(Theme.Palette.textSecondary)
            } else if app.healthConnected {
                LabeledContent("Apple Health", value: "Connected")
                if let sent = app.healthLastSent {
                    LabeledContent("Last sent", value: sent.formatted(.relative(presentation: .named)))
                }
                Button("Send today's totals now") { Task { await app.syncHealth(force: true); healthMessage = "Sent." } }
            } else {
                Button("Connect Apple Health") {
                    Task {
                        do { try await app.connectHealth(); healthMessage = nil }
                        catch { healthMessage = "Apple Health didn't connect. You can try again any time." }
                    }
                }
            }
            if let healthMessage { Text(healthMessage).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary) }
            #if DEBUG
            Button("Add sample Health data") { Task { await app.addSampleHealth(); healthMessage = "Two weeks of sample data sent." } }
            Button("Clear sample Health data", role: .destructive) { Task { await app.clearSampleHealth(); healthMessage = "Sample data cleared." } }
            #endif
        } header: {
            Text("Apple Health")
        } footer: {
            Text("Read only. Just daily totals go to the ship: sleep, resting heart rate, active energy, steps, weight, food energy and workouts.")
        }
    }

    private func load() async {
        await screen.load(using: app)
        quietened = (try? await app.quietened()) ?? []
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
