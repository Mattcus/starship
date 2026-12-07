import Foundation

/// The Rec Room screen (`GET /api/v2/rec`, Phase 5 slice G): now playing, up next, history, picks for
/// "I've got N minutes", and the release tracker's two shelves. Built by plain rules on the ship.
nonisolated struct RecScreen: Codable, Hashable, Sendable {
    var date: String
    var playing: [RecItem]
    var next: [RecItem]
    var history: [RecItem]
    var kinds: [RecKind]
    var picks: [RecPicks]
    var gentle: Bool
    var releases: RecReleases

    func picks(for minutes: Int) -> [RecItem] {
        picks.first { $0.minutes == minutes }?.rows ?? []
    }

    var all: [RecItem] { playing + next + history }
}

nonisolated struct RecKind: Codable, Hashable, Sendable, Identifiable {
    var key: String
    var label: String
    var minutes: Int
    var id: String { key }

    /// "Show" from "Shows"
    var single: String { String(label.dropLast()) }
}

nonisolated struct RecPicks: Codable, Hashable, Sendable {
    var minutes: Int
    var rows: [RecItem]
}

nonisolated struct RecItem: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var kind: String
    var title: String
    var status: String  // want, playing, done, dropped
    var minutes: Int?
    var sitting: Int
    var episodes: Int?
    var season: Int?
    var episode: Int?
    var percent: Int?
    var chapter: String
    var effort: String  // easy or focused
    var rating: Int?
    var genres: [String]
    var year: Int?
    var linked: Bool
    var startedOn: String?
    var finishedOn: String?
    var notes: String
    var progress: String
    var why: String?
    var key: String { id.map(String.init) ?? clientId }

    static func blank(kind: String = "show", sitting: Int = 45) -> RecItem {
        RecItem(id: nil, clientId: UUID().uuidString, kind: kind, title: "", status: "want", minutes: nil, sitting: sitting,
                episodes: nil, season: nil, episode: nil, percent: nil, chapter: "", effort: "easy", rating: nil, genres: [],
                year: nil, linked: false, startedOn: nil, finishedOn: nil, notes: "", progress: "", why: nil)
    }

    var hasEpisodes: Bool { kind == "show" || kind == "podcast" }

    /// "Watched it": the next episode, rolling into a new season after the last one he gave. Worked out here and
    /// sent as the whole record, so a retry from the offline queue can't skip an episode.
    func advanced() -> RecItem {
        var row = self
        row.status = "playing"
        if kind == "show" { row.season = row.season ?? 1 }
        row.episode = (row.episode ?? 0) + 1
        if kind == "show", let episodes, let episode = row.episode, episode > episodes {
            row.season = (row.season ?? 1) + 1
            row.episode = 1
        }
        row.progress = row.progressWords
        return row
    }

    /// Mirrors the ship's progress_words, for the optimistic copy.
    var progressWords: String {
        if kind == "show", let episode {
            return "S\(season ?? 1) E\(episode)" + (episodes.map { " of \($0)" } ?? "")
        }
        if kind == "podcast", let episode { return "Episode \(episode)" }
        if !chapter.isEmpty { return chapter.first?.isLetter == true ? chapter : "Chapter \(chapter)" }
        if let percent, status == "playing" { return "\(percent)%" }
        return ""
    }

    /// "Show · 2022 · S2 E3 of 10"
    func detail(kinds: [RecKind]) -> String {
        let kindWord = kinds.first { $0.key == kind }?.single ?? kind.capitalized
        var bits = [kindWord]
        if let year { bits.append(String(year)) }
        if !progress.isEmpty { bits.append(progress) }
        if effort == "focused" { bits.append("needs focus") }
        return bits.joined(separator: " · ")
    }

    var symbol: String { RecItem.symbol(kind) }

    static func symbol(_ kind: String) -> String {
        switch kind {
        case "film": "film.fill"
        case "game": "gamecontroller.fill"
        case "book": "book.fill"
        case "podcast": "headphones"
        default: "tv.fill"
        }
    }
}

nonisolated struct RecReleases: Codable, Hashable, Sendable {
    var missing: [String]
    var coming: [RecRelease]
    var like: [RecRelease]
    var checkedAt: String?
}

nonisolated struct RecRelease: Codable, Hashable, Sendable, Identifiable {
    var id: Int
    var kind: String
    var title: String
    var shelf: String
    var when: String
    var reason: String
    var genres: [String]
}
