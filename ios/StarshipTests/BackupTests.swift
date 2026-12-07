import Foundation
import Testing
@testable import Starship

/// The phone's own copy of the ship's backup, and the backup status Settings shows (as the ship really sends it).
struct BackupTests {
    static let status = #"""
    {"latest": {"name": "flammington-20261208-030000.db", "at": "2026-12-07T16:00:00+00:00", "size": 3047424}, "kept_here": 14, "copies": [{"place": "iCloud Drive", "ok": true, "at": "2026-12-07T16:00:02+00:00", "problem": ""}, {"place": "Flammington Library", "ok": false, "at": null, "problem": "Not connected"}], "preview": false}
    """#

    func scratch() -> URL {
        FileManager.default.temporaryDirectory.appending(path: "Ship backups \(UUID().uuidString)")
    }

    @Test func theStatusDecodes() throws {
        let status = try APIClient.decoder.decode(BackupStatus.self, from: Data(Self.status.utf8))
        #expect(status.latest?.size == 3_047_424 && status.keptHere == 14)
        #expect(status.copies.map(\.place) == ["iCloud Drive", "Flammington Library"])
        #expect(status.copies[0].at != nil && status.copies[1].problem == "Not connected")
    }

    @Test func namesAndTimesComeFromTheShipsSnapshot() {
        let name = PhoneBackups.fileName(forSnapshot: "flammington-20261208-030000.db")
        #expect(name == "starship-20261208-030000.db.gz")
        let at = PhoneBackups.takenAt(URL(filePath: "/x/\(name)"))
        #expect(at == ServerDate.parse("2026-12-07T16:00:00Z"))  // 3 am in Melbourne
    }

    @Test func onlyRealBackupsAreKeptAndJustTheLatestThree() throws {
        let folder = scratch()
        #expect(throws: APIError.self) { try PhoneBackups.save(Data("{\"detail\": \"nope\"}".utf8), name: "starship-x.db.gz", in: folder) }
        let gzip = Data([0x1f, 0x8b, 0x08, 0x00])
        for day in 1...5 {
            try PhoneBackups.save(gzip, name: "starship-2026120\(day)-030000.db.gz", in: folder)
        }
        #expect(PhoneBackups.copies(in: folder).map(\.lastPathComponent)
                == ["starship-20261205-030000.db.gz", "starship-20261204-030000.db.gz", "starship-20261203-030000.db.gz"])
        try? FileManager.default.removeItem(at: folder)
    }

    @Test func itChecksAtMostOnceADay() {
        let folder = scratch()
        #expect(PhoneBackups.isDue(in: folder))
        PhoneBackups.markChecked(in: folder)
        #expect(!PhoneBackups.isDue(in: folder))
        #expect(PhoneBackups.isDue(now: .now.addingTimeInterval(21 * 60 * 60), in: folder))
        try? FileManager.default.removeItem(at: folder)
    }
}

/// Catch-up A: the reason line and quietened kinds, as the ship really sends them.
struct WhyTests {
    @Test func aSuggestionCarriesItsReason() throws {
        let json = #"{"key": "commitment-1", "kind": "commitment", "track": "life", "title": "Ring the plumber", "detail": "You said you'd do this today", "room": "bridge", "commitment_id": 1, "score": 65.0, "why": "Day off · you said you'd do it today"}"#
        let item = try APIClient.decoder.decode(TopItem.self, from: Data(json.utf8))
        #expect(item.why == "Day off · you said you'd do it today")
        let old = #"{"key": "x", "kind": "inbox", "track": "life", "title": "Buy rosin"}"#
        #expect(try APIClient.decoder.decode(TopItem.self, from: Data(old.utf8)).why == nil)  // a Bridge cached before this
    }

    @Test func quietenedKindsDecode() throws {
        let json = #"[{"key": "commitment:office", "kind": "commitment", "day_type": "office", "label": "Things you said you'd do on office days", "since": "2026-12-08T00:00:00+00:00"}]"#
        let kinds = try APIClient.decoder.decode([QuietenedKind].self, from: Data(json.utf8))
        #expect(kinds.first?.dayType == "office" && kinds.first?.label.hasSuffix("office days") == true)
    }
}
