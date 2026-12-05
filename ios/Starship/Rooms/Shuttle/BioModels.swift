import Foundation

/// The bio library from `GET /api/v2/bio`: what pitches and cover letters are written from.
nonisolated struct BioLibrary: Codable, Hashable, Sendable {
    var profile: BioProfile
    var credits: [CreditRow]
}

nonisolated struct BioProfile: Codable, Hashable, Sendable {
    var name = ""
    var bio = ""
    var skills = ""
    var portfolioLinks = ""
    var tonePreferences = ""
}

nonisolated struct CreditRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var role: String?
    var kind: String?
    var organisation: String?
    var year: Int?
    var link: String?
    var notes: String?
    var useInPitches: Bool
}

/// A past credit, added or edited in full. The year is always sent, so clearing it clears it on the ship.
nonisolated struct NewCredit: Encodable, Hashable, Sendable {
    var title = ""
    var role = ""
    var kind = "other"
    var organisation = ""
    var year: Int?
    var link = ""
    var notes = ""
    var useInPitches = true
    var clientId = UUID().uuidString

    enum CodingKeys: String, CodingKey { case title, role, kind, organisation, year, link, notes, useInPitches, clientId }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        try box.encode(title, forKey: .title)
        try box.encode(role, forKey: .role)
        try box.encode(kind, forKey: .kind)
        try box.encode(organisation, forKey: .organisation)
        try box.encode(year, forKey: .year)
        try box.encode(link, forKey: .link)
        try box.encode(notes, forKey: .notes)
        try box.encode(useInPitches, forKey: .useInPitches)
        try box.encode(clientId, forKey: .clientId)
    }

    init() {}

    init(_ row: CreditRow) {
        title = row.title
        role = row.role ?? ""
        kind = row.kind ?? "other"
        organisation = row.organisation ?? ""
        year = row.year
        link = row.link ?? ""
        notes = row.notes ?? ""
        useInPitches = row.useInPitches
    }
}

/// Only the profile fields that changed are sent.
nonisolated struct BioChange: Encodable, Hashable, Sendable {
    var name: String?
    var bio: String?
    var skills: String?
    var portfolioLinks: String?
    var tonePreferences: String?

    static func between(_ before: BioProfile, _ after: BioProfile) -> BioChange {
        BioChange(name: after.name != before.name ? after.name : nil,
                  bio: after.bio != before.bio ? after.bio : nil,
                  skills: after.skills != before.skills ? after.skills : nil,
                  portfolioLinks: after.portfolioLinks != before.portfolioLinks ? after.portfolioLinks : nil,
                  tonePreferences: after.tonePreferences != before.tonePreferences ? after.tonePreferences : nil)
    }

    var isEmpty: Bool { self == BioChange() }
}

enum BioRoute {
    static let value = "bio"
}

enum CreditWords {
    static let kinds: [(key: String, label: String)] = [("film", "Film"), ("tv", "TV"), ("theatre", "Theatre"), ("game", "Game"),
                                                       ("music", "Music"), ("commercial", "Commercial"), ("other", "Other")]

    static func kind(_ key: String?) -> String { kinds.first { $0.key == key }?.label ?? "Other" }

    static func subtitle(_ row: CreditRow) -> String {
        [row.role, row.organisation, row.year.map(String.init)].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

/// The two drafts an opportunity can carry.
enum DraftKind: String, CaseIterable, Identifiable {
    case pitch
    case coverLetter = "cover_letter"

    var id: String { rawValue }
    var label: String { self == .pitch ? "Pitch" : "Cover letter" }
    var write: String { self == .pitch ? "Write a pitch" : "Write a cover letter" }

    func text(in item: OpportunityDetail) -> String? {
        let text = (self == .pitch ? item.pitchDraft : item.coverLetterDraft)?.trimmingCharacters(in: .whitespacesAndNewlines)
        return text?.isEmpty == false ? text : nil
    }

    func set(_ text: String, in item: inout OpportunityDetail) {
        if self == .pitch { item.pitchDraft = text } else { item.coverLetterDraft = text }
    }
}

extension BioLibrary {
    /// The library with a just-added credit shown (newest year first), until the ship has it.
    func adding(_ new: NewCredit, localId: Int) -> BioLibrary {
        var copy = self
        copy.credits.append(CreditRow(id: localId, title: new.title, role: new.role, kind: new.kind, organisation: new.organisation,
                                      year: new.year, link: new.link, notes: new.notes, useInPitches: new.useInPitches))
        copy.credits.sort { ($0.year ?? 0, $0.id) > ($1.year ?? 0, $1.id) }
        return copy
    }
}
