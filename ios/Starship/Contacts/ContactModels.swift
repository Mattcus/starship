import Foundation

/// The contact book from `GET /api/v2/contacts`.
nonisolated struct ContactBook: Codable, Hashable, Sendable {
    var contacts: [ContactRow]
}

nonisolated struct ContactRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
    var organisation: String?
    var role: String?
    var field: String?
    var kind: String?
    var lastContacted: String?
    var opportunities: Int?
    var fromApple: Bool?
}

nonisolated struct ContactOpportunity: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let title: String
    let phoneStage: String
    let stageLabel: String
}

/// One person in full, from `GET /api/v2/contacts/{id}`.
nonisolated struct ContactDetail: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
    var organisation: String?
    var role: String?
    var field: String?
    var kind: String?
    var lastContacted: String?
    var opportunities: Int?
    var fromApple: Bool?
    var email: String?
    var notes: String?
    var links: [String]?
    var relationshipStatus: String?
    var opportunityList: [ContactOpportunity]?
}

/// A person Marcus adds, or brings in from Apple Contacts ("apple:<identifier>" as the client id, so it's saved once).
nonisolated struct NewContact: Codable, Hashable, Sendable {
    var name = ""
    var organisation = ""
    var role = ""
    var field = ""
    var contactType = "other"
    var email = ""
    var notes = ""
    var links: [String] = []
    var clientId = UUID().uuidString
}

/// Only the fields that changed are sent.
nonisolated struct ContactEdit: Codable, Hashable, Sendable {
    var name: String?
    var organisation: String?
    var role: String?
    var field: String?
    var contactType: String?
    var email: String?
    var notes: String?
}

enum ContactRoute {
    static let list = "contacts"
    static func value(_ id: Int) -> String { "contact:\(id)" }
    static func id(from value: String) -> Int? { value.hasPrefix("contact:") ? Int(value.dropFirst(8)) : nil }
}

enum ContactWords {
    static let kinds: [(key: String, label: String)] = [("client", "Client"), ("collaborator", "Collaborator"), ("journalist", "Press"),
                                                       ("peer", "Peer"), ("other", "Other")]

    static func kind(_ key: String?) -> String { kinds.first { $0.key == key }?.label ?? "Other" }

    /// "In touch today", "Last in touch 3 weeks ago", "Not in touch yet".
    static func lastInTouch(_ iso: String?, now: Date = .now) -> String {
        guard let iso, let date = ServerDate.parse(iso) else { return "Not in touch yet" }
        if Calendar.current.isDate(date, inSameDayAs: now) { return "In touch today" }
        let relative = RelativeDateTimeFormatter()
        relative.unitsStyle = .full
        return "Last in touch " + relative.localizedString(for: date, relativeTo: now)
    }

    static func subtitle(organisation: String?, role: String?) -> String? {
        let bits = [role, organisation].compactMap { $0 }.filter { !$0.isEmpty }
        return bits.isEmpty ? nil : bits.joined(separator: " · ")
    }
}

extension ContactBook {
    /// The book with a just-added person shown, until the ship has them.
    func adding(_ new: NewContact, localId: Int) -> ContactBook {
        var copy = self
        guard !contacts.contains(where: { $0.name == new.name && $0.organisation == new.organisation }) else { return self }
        copy.contacts.append(ContactRow(id: localId, name: new.name, organisation: new.organisation, role: new.role, field: new.field,
                                        kind: new.contactType, lastContacted: nil, opportunities: 0,
                                        fromApple: new.clientId.hasPrefix("apple:")))
        copy.contacts.sort { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
        return copy
    }
}
