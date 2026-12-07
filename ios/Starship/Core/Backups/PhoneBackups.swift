import Foundation

/// The ship's newest nightly backup, kept on the phone too: Files › On My iPhone › Starship › Ship backups.
/// Checked at most once a day when the app opens (one small status call), downloaded only when the ship has a newer one,
/// and the latest three kept. If the Mac mini is ever lost, AirDrop one to a Mac and run backend/scripts/restore.sh.
nonisolated enum PhoneBackups {
    static let keep = 3
    static let checkEvery: TimeInterval = 20 * 60 * 60
    static var folder: URL { URL.documentsDirectory.appending(path: "Ship backups") }

    /// Copies here, newest first (the names carry the ship's date and time, so name order is time order).
    static func copies(in folder: URL = folder) -> [URL] {
        let names = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        return names.filter { $0.lastPathComponent.hasPrefix("starship-") && $0.pathExtension == "gz" }
            .sorted { $0.lastPathComponent > $1.lastPathComponent }
    }

    /// The name the phone keeps a ship snapshot under: "flammington-20261208-030000.db" → "starship-20261208-030000.db.gz".
    static func fileName(forSnapshot name: String) -> String {
        name.replacingOccurrences(of: "flammington-", with: "starship-").replacingOccurrences(of: ".db", with: "") + ".db.gz"
    }

    /// When the phone last checked: the "checked" stamp file, else never.
    static func lastChecked(in folder: URL = folder) -> Date? {
        (try? FileManager.default.attributesOfItem(atPath: folder.appending(path: ".checked").path(percentEncoded: false)))?[.modificationDate] as? Date
    }

    static func isDue(now: Date = .now, in folder: URL = folder) -> Bool {
        guard let last = lastChecked(in: folder) else { return true }
        return now.timeIntervalSince(last) >= checkEvery
    }

    static func markChecked(in folder: URL = folder) {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: folder.appending(path: ".checked").path(percentEncoded: false), contents: Data())
    }

    /// Keep a downloaded backup. Refuses anything that isn't gzip (a server error page, say), then keeps the latest three.
    @discardableResult
    static func save(_ data: Data, name: String, in folder: URL = folder) throws -> URL {
        guard data.count > 2, data.prefix(2) == Data([0x1f, 0x8b]) else { throw APIError.badResponse }
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let target = folder.appending(path: name)
        try data.write(to: target, options: [.atomic, .completeFileProtection])
        for old in copies(in: folder).dropFirst(keep) { try? FileManager.default.removeItem(at: old) }
        return target
    }

    static func size(_ url: URL) -> Int {
        ((try? FileManager.default.attributesOfItem(atPath: url.path(percentEncoded: false)))?[.size] as? Int) ?? 0
    }

    /// "starship-20261208-030000.db.gz" → that date and time (the Mac's local time, which is Melbourne).
    static func takenAt(_ url: URL) -> Date? {
        let parts = url.lastPathComponent.split(separator: "-")
        guard parts.count >= 3 else { return nil }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = TimeZone(identifier: "Australia/Melbourne")
        formatter.dateFormat = "yyyyMMddHHmmss"
        return formatter.date(from: String(parts[1]) + String(parts[2].prefix(6)))
    }
}

/// `GET /api/v2/backups`: the newest snapshot on the Mac and how each copy away from it is doing.
nonisolated struct BackupStatus: Codable, Hashable, Sendable {
    var latest: BackupSnapshot?
    var keptHere: Int
    var copies: [BackupCopy]
    var preview: Bool
}

nonisolated struct BackupSnapshot: Codable, Hashable, Sendable {
    var name: String
    var at: Date
    var size: Int
}

nonisolated struct BackupCopy: Codable, Hashable, Identifiable, Sendable {
    var place: String
    var ok: Bool
    var at: Date?
    var problem: String
    var id: String { place }
}
