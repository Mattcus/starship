import SwiftUI

/// Settings › Backups: the nightly backup on the Mac mini, the copies kept away from it (iCloud Drive, a backup drive),
/// and the copy on this iPhone, with "Save a copy now" and a way to send one to a Mac.
struct BackupsSection: View {
    @Environment(AppModel.self) private var app
    @State private var status: BackupStatus?
    @State private var phoneCopies: [URL] = []
    @State private var saving = false
    @State private var message: String?

    var body: some View {
        Section {
            if let latest = status?.latest {
                row("On the Mac mini", detail: "\(when(latest.at)) · \(kept(status?.keptHere ?? 0))", ok: true)
            } else if status != nil {
                row("On the Mac mini", detail: "The first one runs tonight at 3 am", ok: nil)
            }
            ForEach(status?.copies ?? []) { copy in
                row(copy.place, detail: detail(copy), ok: copy.ok ? !isOld(copy.at) : (Self.quiet(copy) ? nil : false))
            }
            if status?.preview == true {
                Text("This is the preview copy, so nothing is copied off the Mac.")
                    .font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
            if let newest = phoneCopies.first {
                row("On this iPhone", detail: PhoneBackups.takenAt(newest).map(when) ?? newest.lastPathComponent,
                    ok: !isOld(PhoneBackups.takenAt(newest)))
                ShareLink(item: newest) { Label("Send the newest copy", systemImage: "square.and.arrow.up") }
            } else {
                row("On this iPhone", detail: "Not yet", ok: nil)
            }
            Button {
                Task { await saveNow() }
            } label: {
                HStack {
                    Label("Save a copy now", systemImage: "arrow.down.doc")
                    if saving { Spacer(); ProgressView() }
                }
            }
            .disabled(saving)
            if let message {
                Text(message).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
        } header: {
            Text("Backups")
        } footer: {
            Text("Every night at 3 am. The phone keeps the latest three in Files › On My iPhone › Starship › Ship backups. To restore, run backend/scripts/restore.sh on the Mac.")
        }
        .task { await load() }
    }

    private func row(_ title: String, detail: String, ok: Bool?) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Image(systemName: ok == true ? "checkmark.circle.fill" : ok == false ? "exclamationmark.triangle.fill" : "circle.dashed")
                .foregroundStyle(ok == true ? Theme.Palette.success : ok == false ? Theme.Palette.warning : Theme.Palette.textFaint)
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                Text(detail).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textSecondary)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private func detail(_ copy: BackupCopy) -> String {
        let last = copy.at.map { "Last copy \(when($0))" }
        if copy.ok { return last ?? "Copied" }
        return [copy.problem, last].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Not a problem, just not there yet: a drive that isn't plugged in, or a place that hasn't had its first night.
    static func quiet(_ copy: BackupCopy) -> Bool {
        copy.problem == "Not connected" || (copy.at == nil && copy.problem.hasPrefix("Waiting"))
    }

    private func kept(_ count: Int) -> String { count == 1 ? "1 kept" : "\(count) kept" }

    /// Older than two days means a nightly copy was missed.
    private func isOld(_ date: Date?) -> Bool {
        guard let date else { return true }
        return Date.now.timeIntervalSince(date) > 2 * 24 * 60 * 60
    }

    private func when(_ date: Date) -> String {
        date.formatted(.relative(presentation: .named))
    }

    private func load() async {
        phoneCopies = PhoneBackups.copies()
        status = try? await app.backupStatus()
        if await app.keepPhoneBackup() { phoneCopies = PhoneBackups.copies() }
    }

    private func saveNow() async {
        saving = true
        message = nil
        do {
            try await app.backupNow()
        } catch {
            message = (error as? APIError)?.message ?? "Couldn't save a copy. Try again with the ship in reach."
        }
        phoneCopies = PhoneBackups.copies()
        status = try? await app.backupStatus()
        saving = false
    }
}
