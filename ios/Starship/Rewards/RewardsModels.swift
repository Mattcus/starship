import Foundation

/// The trophy room (`GET /api/v2/rewards`, Phase 5 slice I): trophies and badges from plain rules, what they
/// unlocked (decorations for the rooms, crew look parts), and real treats when he's switched them on.
nonisolated struct RewardsScreen: Codable, Hashable, Sendable {
    var today: String
    var counts: TrophyCounts
    var trophies: [TrophyRecord]
    var unlocks: [UnlockRecord]
    var nextUnlock: NextUnlock?
    var decorPerRoom: Int
    var rooms: [RoomChoice]
    var treatsOn: Bool
    var treats: [TreatRecord]
    var budget: TreatBudget?
    var quests: [TreatTarget]
    var goals: [TreatTarget]

    var decorations: [UnlockRecord] { unlocks.filter { $0.kind == "decor" } }
    var looks: [UnlockRecord] { unlocks.filter { $0.kind == "avatar" } }

    /// Crew look options he's unlocked, as "part:option" (matching `AvatarPart.rewardKey`).
    var unlockedLooks: Set<String> { Set(looks.map { "\($0.part):\($0.option)" }) }

    func roomName(_ key: String) -> String { rooms.first { $0.key == key }?.name ?? key.capitalized }

    /// How many pieces a room already holds, leaving out the one being moved.
    func pieces(in room: String, except key: String) -> Int {
        decorations.filter { $0.room == room && $0.key != key }.count
    }

    /// Mark everything seen here at once (the ship is told too).
    mutating func markSeen() {
        for index in trophies.indices { trophies[index].seen = true }
        counts.new = 0
    }

    mutating func place(_ key: String, in room: String) {
        if let index = unlocks.firstIndex(where: { $0.key == key }) { unlocks[index].room = room }
    }
}

nonisolated struct TrophyCounts: Codable, Hashable, Sendable {
    var trophies: Int
    var badges: Int
    var new: Int
}

nonisolated struct TrophyRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int
    var key: String
    var kind: String   // trophy or badge
    var tier: String   // bronze, silver or gold
    var title: String
    var detail: String
    var room: String
    var earnedOn: String?
    var seen: Bool
    var unlock: TrophyUnlock?

    var symbol: String { kind == "badge" ? "rosette" : "trophy.fill" }

    /// "Earned 7 Dec 2026"
    var earnedWords: String {
        guard let day = QuartersDay.date(earnedOn) else { return "" }
        return "Earned " + day.formatted(.dateTime.day().month(.abbreviated).year())
    }
}

nonisolated struct TrophyUnlock: Codable, Hashable, Sendable {
    var key: String
    var label: String
}

nonisolated struct UnlockRecord: Codable, Hashable, Sendable, Identifiable {
    var key: String
    var kind: String   // decor or avatar
    var part: String
    var option: String
    var label: String
    var room: String   // where a decoration stands; "" when put away
    var earnedOn: String?
    var id: String { key }

    /// The piece's own name for drawing: "decor:plant" → "plant".
    var decor: String { key.hasPrefix("decor:") ? String(key.dropFirst(6)) : key }

    var symbol: String { kind == "avatar" ? "person.crop.circle.badge.plus" : DecorPiece.symbol(decor) }
}

nonisolated struct NextUnlock: Codable, Hashable, Sendable {
    var key: String
    var kind: String
    var label: String
}

nonisolated struct RoomChoice: Codable, Hashable, Sendable, Identifiable {
    var key: String
    var name: String
    var id: String { key }
}

nonisolated struct TreatTarget: Codable, Hashable, Sendable, Identifiable {
    var id: Int
    var title: String
}

nonisolated struct TreatBudget: Codable, Hashable, Sendable {
    var incomeCents: Int
    var setAsideCents: Int
    var hadCents: Int
    var spareCents: Int
}

nonisolated struct TreatRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var forKind: String   // quest, goal or other
    var forId: Int?
    var forTitle: String
    var costCents: Int?
    var status: String    // waiting, earned or had
    var earnedOn: String?
    var hadOn: String?
    var budgetFits: Bool?
    var budgetWords: String?
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> TreatRecord {
        TreatRecord(id: nil, clientId: UUID().uuidString, title: "", forKind: "quest", forId: nil, forTitle: "", costCents: nil,
                    status: "waiting", earnedOn: nil, hadOn: nil, budgetFits: nil, budgetWords: nil)
    }

    var statusWords: String {
        switch status {
        case "earned": "Earned. Treat yourself"
        case "had": "Had it"
        default: "When you finish \(forTitle.isEmpty ? "it" : forTitle)"
        }
    }

    /// What goes to the ship: the editable fields only.
    var body: TreatBody {
        TreatBody(id: id, clientId: clientId, title: title, forKind: forKind, forId: forKind == "other" ? nil : forId,
                  forTitle: forTitle, costCents: costCents, status: status)
    }
}

nonisolated struct TreatBody: Codable, Hashable, Sendable {
    var id: Int?
    var clientId: String
    var title: String
    var forKind: String
    var forId: Int?
    var forTitle: String
    var costCents: Int?
    var status: String
}

/// A decoration standing in a room on the carousel: which piece and which of the room's two spots.
nonisolated struct RoomDecor: Codable, Hashable, Sendable {
    var key: String
    var spot: Int
}

/// The Bridge's trophy button: how many, and how many he hasn't looked at.
nonisolated struct BridgeTrophies: Codable, Hashable, Sendable {
    var total: Int
    var new: Int
}

nonisolated enum DecorPiece {
    static func symbol(_ key: String) -> String {
        switch key {
        case "plant": "leaf.fill"
        case "lamp": "lamp.floor.fill"
        case "rug": "circle.dashed"
        case "trophy": "trophy.fill"
        case "globe": "globe.asia.australia.fill"
        case "beanbag": "sofa.fill"
        case "tank": "fish.fill"
        case "neon": "lightbulb.max.fill"
        default: "sparkles"
        }
    }
}
