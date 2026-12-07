import Foundation

/// The outfit engine's answer for today (or tomorrow after 7pm), inside the Wardrobe screen. Plain rules on the ship.
nonisolated struct OutfitPick: Codable, Hashable, Sendable {
    var title: String
    var date: String
    var dayType: String
    var dayLabel: String
    var dress: DressNeed
    var warmth: Int
    var needOuter: Bool
    var pick: Outfit?
    var alternatives: [Outfit]
    var missing: [String]
    var weatherLine: String
    // Slice E. Optional, so a Wardrobe cached by an older build still opens.
    var options: [OutfitOptions]?  // every ready piece per slot, best first, for the customiser
    var worn: WearRecord?  // what he said he's wearing that day
    var wearing: Outfit?  // that outfit in full, when it isn't the pick; nil again on a new day

    /// What the big mannequin wears: what he said he's wearing, else Sasha's pick.
    var shown: Outfit? {
        if let wearing, wearing.isWorn(worn) { return wearing }
        return pick
    }

    /// The other ways to go under it. Once he's wearing something else, Sasha's pick moves down here so he can go back to it.
    var others: [Outfit] {
        let rest = alternatives.filter { !$0.isWorn(worn) }
        guard let pick, let shown, shown != pick else { return rest }
        var original = pick
        original.reason = "Sasha's pick · " + pick.reason
        return [original] + rest
    }

    /// The outfit to show straight away after "Wearing this", before the ship answers (or offline).
    func wearing(_ ids: [Int], outfitId: Int?, items: [WardrobeItem], saved: [SavedOutfit], layers: [String: String]) -> Outfit? {
        if let pick, Set(pick.itemIds) == Set(ids) { return nil }
        if var other = alternatives.first(where: { Set($0.itemIds) == Set(ids) }) {
            other.reason = other.reason.components(separatedBy: " · ").last ?? other.reason  // not "A bit dressier" any more
            return other
        }
        let look = saved.first { $0.id == outfitId }
        let pieces = look?.pieces ?? Wardrobe.slotOrder.compactMap { slot in
            items.first { ids.contains($0.id) && $0.layer == slot }.map { OutfitPiece(slot: slot, slotLabel: layers[slot] ?? slot, item: $0) }
        }
        guard !pieces.isEmpty else { return nil }
        return Outfit(pieces: pieces, itemIds: pieces.map(\.item.id), reason: look.map { "Your saved “\($0.name)”" } ?? "Your own outfit",
                      warnings: [], score: 0, saved: look.map { SavedRef(id: $0.id, name: $0.name) })
    }
}

nonisolated struct DressNeed: Codable, Hashable, Sendable {
    var level: String
    var label: String
    var event: String
    var formality: Int
}

nonisolated struct Outfit: Codable, Hashable, Sendable {
    var pieces: [OutfitPiece]
    var itemIds: [Int]
    var reason: String
    var warnings: [String]
    var score: Double
    var saved: SavedRef?  // set when this is one of his saved outfits (slice E)

    /// Whether he's already said he's wearing exactly this.
    func isWorn(_ worn: WearRecord?) -> Bool { worn.map { Set($0.itemIds) == Set(itemIds) } ?? false }
}

nonisolated struct OutfitPiece: Codable, Hashable, Sendable {
    var slot: String
    var slotLabel: String
    var item: WardrobeItem
}

nonisolated struct OutfitOptions: Codable, Hashable, Sendable {
    var slot: String
    var slotLabel: String
    var itemIds: [Int]
}

nonisolated struct WearRecord: Codable, Hashable, Sendable {
    var id: Int?
    var date: String
    var itemIds: [Int]
    var outfitId: Int?
    var source: String
}

nonisolated struct SavedRef: Codable, Hashable, Sendable {
    var id: Int
    var name: String
}

nonisolated struct SavedOutfit: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var clientId: String
    var name: String
    var itemIds: [Int]
    var pieces: [OutfitPiece]
    var ready: Bool
}

/// The ship's answer for pieces Marcus put together in the customiser.
nonisolated struct OutfitCheck: Codable, Hashable, Sendable {
    var date: String
    var itemIds: [Int]
    var reason: String
    var warnings: [String]
}

/// The Bridge's morning outfit (slice E): on the Now card with "Wearing this" and "Change".
nonisolated struct BridgeOutfit: Codable, Hashable, Sendable {
    var date: String
    var pick: Outfit
    var worn: WearRecord?
    var wearing: Outfit?  // what he's wearing, when it isn't the pick
    var dress: DressNeed

    var shown: Outfit { wearing.map { $0.isWorn(worn) ? $0 : pick } ?? pick }
}

/// How Sasha picks (`GET /api/v2/wardrobe/style`): the style rules and the dress level of events and calendars.
nonisolated struct StyleScreen: Codable, Hashable, Sendable {
    var rules: [StyleRule]
    var dress: DressScreen
}

nonisolated struct StyleRule: Codable, Hashable, Identifiable, Sendable {
    var key: String
    var label: String
    var description: String
    var kind: String  // scale, number, toggle or choice
    var value: StyleValue
    var `default`: StyleValue
    var min: Int?
    var max: Int?
    var choices: [StyleChoice]
    var setBy: String
    var why: String
    var id: String { key }
}

nonisolated struct StyleChoice: Codable, Hashable, Sendable {
    var key: String
    var label: String
}

/// A rule's value: on/off, a number, or a choice.
nonisolated enum StyleValue: Codable, Hashable, Sendable {
    case bool(Bool), int(Int), text(String)

    init(from decoder: Decoder) throws {
        let box = try decoder.singleValueContainer()
        if let value = try? box.decode(Bool.self) { self = .bool(value) }
        else if let value = try? box.decode(Int.self) { self = .int(value) }
        else { self = .text(try box.decode(String.self)) }
    }

    func encode(to encoder: Encoder) throws {
        var box = encoder.singleValueContainer()
        switch self {
        case .bool(let value): try box.encode(value)
        case .int(let value): try box.encode(value)
        case .text(let value): try box.encode(value)
        }
    }

    var bool: Bool { if case .bool(let value) = self { value } else { false } }
    var int: Int { if case .int(let value) = self { value } else { 0 } }
    var text: String { if case .text(let value) = self { value } else { "" } }
}

nonisolated struct DressScreen: Codable, Hashable, Sendable {
    var events: [DressEvent]
    var calendars: [DressCalendar]
    var levels: [String: String]
}

nonisolated struct DressEvent: Codable, Hashable, Identifiable, Sendable {
    var title: String
    var calendar: String
    var nextAt: String
    var level: String
    var calendarLevel: String
    var id: String { title }
}

nonisolated struct DressCalendar: Codable, Hashable, Identifiable, Sendable {
    var name: String
    var role: String
    var level: String
    var id: String { name }
}

enum Dress {
    static let order = ["casual", "smart_casual", "smart", "formal"]
}
