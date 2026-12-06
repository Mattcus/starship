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
}

nonisolated struct OutfitPiece: Codable, Hashable, Sendable {
    var slot: String
    var slotLabel: String
    var item: WardrobeItem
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
