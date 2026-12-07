import Foundation
import Observation

/// A crew member's look: one option key per part. Saved on the ship as `avatar_spec`.
/// A part left empty is filled from the crew member's id, so everyone has a steady look before it's built.
nonisolated struct AvatarSpec: Codable, Hashable, Sendable {
    var skin: String?
    var face: String?
    var hair: String?
    var hairColor: String?
    var eyes: String?
    var brows: String?
    var eyewear: String?
    var facialHair: String?
    var headwear: String?
    var collar: String?
    var collarColor: String?
    var background: String?

    init() {}

    /// Tolerant: a part the ship sends in a shape this version doesn't expect is simply left empty.
    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        for part in AvatarPart.allCases {
            if let key = CodingKeys(stringValue: part.rawValue) { self[part] = try? container.decodeIfPresent(String.self, forKey: key) }
        }
    }

    var isEmpty: Bool { self == AvatarSpec() }

    subscript(part: AvatarPart) -> String? {
        get {
            switch part {
            case .skin: skin
            case .face: face
            case .hair: hair
            case .hairColor: hairColor
            case .eyes: eyes
            case .brows: brows
            case .eyewear: eyewear
            case .facialHair: facialHair
            case .headwear: headwear
            case .collar: collar
            case .collarColor: collarColor
            case .background: background
            }
        }
        set {
            switch part {
            case .skin: skin = newValue
            case .face: face = newValue
            case .hair: hair = newValue
            case .hairColor: hairColor = newValue
            case .eyes: eyes = newValue
            case .brows: brows = newValue
            case .eyewear: eyewear = newValue
            case .facialHair: facialHair = newValue
            case .headwear: headwear = newValue
            case .collar: collar = newValue
            case .collarColor: collarColor = newValue
            case .background: background = newValue
            }
        }
    }

    /// Every part set to a known option: gaps (and options this version doesn't know) come from the seed.
    func resolved(seed: Int) -> AvatarSpec {
        // Mix the id first, so crew with neighbouring ids don't get look-alike defaults.
        var generator = SeededGenerator(seed: (UInt64(truncatingIfNeeded: seed) &* 0xD6E8_FEB8_6659_FD93) ^ 0xA076_1D64_78BD_642F)
        _ = generator.next()
        let fallback = Self.random(using: &generator, plain: true)
        var spec = self
        for part in AvatarPart.allCases where !part.keys.contains(spec[part] ?? "") {
            spec[part] = fallback[part]
        }
        return spec
    }

    /// A fresh random look. `plain` keeps the rarer extras (eyewear, headwear, facial hair) mostly off.
    static func random<G: RandomNumberGenerator>(using generator: inout G, plain: Bool = false) -> AvatarSpec {
        var spec = AvatarSpec()
        for part in AvatarPart.allCases {
            let keys = part.everydayKeys
            if part.isExtra, Int.random(in: 0..<10, using: &generator) < (plain ? 7 : 5) {
                spec[part] = keys[0]  // "none"
            } else {
                spec[part] = keys[Int.random(in: 0..<keys.count, using: &generator)]
            }
        }
        return spec
    }
}

/// The parts of the bust, in the order the builder shows them.
nonisolated enum AvatarPart: String, CaseIterable, Identifiable, Sendable {
    case skin, face, hair, hairColor, eyes, brows, eyewear, facialHair, headwear, collar, collarColor, background

    var id: String { rawValue }

    var label: String {
        switch self {
        case .skin: "Skin"
        case .face: "Face"
        case .hair: "Hair"
        case .hairColor: "Hair colour"
        case .eyes: "Eyes"
        case .brows: "Brows"
        case .eyewear: "Eyewear"
        case .facialHair: "Facial hair"
        case .headwear: "Headwear"
        case .collar: "Collar"
        case .collarColor: "Top colour"
        case .background: "Background"
        }
    }

    /// Colour parts are picked from swatches; the rest from little previews of the bust.
    var isColour: Bool { [.skin, .hairColor, .collarColor, .background].contains(self) }
    var isExtra: Bool { [.eyewear, .facialHair, .headwear].contains(self) }

    var options: [(key: String, label: String)] {
        switch self {
        case .skin: [("s1", "Porcelain"), ("s2", "Light"), ("s3", "Warm"), ("s4", "Tan"), ("s5", "Bronze"), ("s6", "Brown"),
                     ("s7", "Deep"), ("s8", "Ebony")]
        case .face: [("oval", "Oval"), ("round", "Round"), ("square", "Square"), ("long", "Long")]
        case .hair: [("none", "None"), ("buzz", "Buzz"), ("short", "Short"), ("side", "Side part"), ("curly", "Curly"),
                     ("bob", "Bob"), ("long", "Long"), ("bun", "Bun"), ("mohawk", "Mohawk"), ("afro", "Afro")]
        case .hairColor: [("black", "Black"), ("brown", "Brown"), ("auburn", "Auburn"), ("blonde", "Blonde"), ("grey", "Grey"),
                          ("white", "White"), ("blue", "Blue"), ("pink", "Pink"), ("green", "Green"), ("silver", "Silver")]
        case .eyes: [("round", "Round"), ("almond", "Almond"), ("sleepy", "Sleepy"), ("wide", "Wide")]
        case .brows: [("straight", "Straight"), ("arched", "Arched"), ("thick", "Thick"), ("thin", "Thin")]
        case .eyewear: [("none", "None"), ("round", "Round"), ("square", "Square"), ("visor", "Visor"), ("monocle", "Monocle"), ("stars", "Star shades")]
        case .facialHair: [("none", "None"), ("stubble", "Stubble"), ("moustache", "Moustache"), ("goatee", "Goatee"),
                           ("beard", "Beard")]
        case .headwear: [("none", "None"), ("cap", "Cap"), ("beanie", "Beanie"), ("headset", "Headset"), ("beret", "Beret"),
                          ("captain", "Captain's hat"), ("crown", "Crown"), ("helmet", "Space helmet")]
        case .collar: [("crew", "Crew neck"), ("vneck", "V-neck"), ("uniform", "Uniform"), ("hoodie", "Hoodie"),
                       ("turtleneck", "Turtleneck"), ("jacket", "Flight jacket")]
        case .collarColor: [("navy", "Navy"), ("teal", "Teal"), ("red", "Red"), ("olive", "Olive"), ("purple", "Purple"),
                            ("grey", "Grey"), ("white", "White"), ("gold", "Gold"), ("silver", "Silver")]
        case .background: [("crew", "Their colour"), ("night", "Night"), ("plum", "Plum"), ("sea", "Sea"), ("rust", "Rust"),
                           ("wine", "Wine"), ("slate", "Slate"), ("gold", "Gold")]
        }
    }

    var keys: [String] { options.map(\.key) }

    /// Options unlocked by trophies (Phase 5 slice I), as "part:option". They're never picked at random.
    static let rewards: Set<String> = ["headwear:captain", "headwear:crown", "headwear:helmet", "eyewear:stars", "collar:jacket",
                                       "collarColor:silver", "hairColor:silver", "background:gold"]

    func rewardKey(_ option: String) -> String { "\(rawValue):\(option)" }
    func isReward(_ option: String) -> Bool { Self.rewards.contains(rewardKey(option)) }

    /// The everyday options, for random looks.
    var everydayKeys: [String] { keys.filter { !isReward($0) } }
}

/// The four faces the builder previews. Rooms pick one from what's going on.
nonisolated enum AvatarExpression: String, CaseIterable, Identifiable, Sendable {
    case neutral, happy, focused, surprised
    var id: String { rawValue }
    var label: String { rawValue.capitalized }
}

/// A small repeatable random source (SplitMix64), so a crew member's default look never changes.
nonisolated struct SeededGenerator: RandomNumberGenerator {
    private var state: UInt64
    init(seed: UInt64) { state = seed }
    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}

/// Looks saved on this phone, shown at once everywhere the crew appear, before and after they reach the ship.
@Observable
final class LookBook {
    static let shared = LookBook()
    private static let storeKey = "crewLooks"
    private(set) var looks: [Int: AvatarSpec] = [:]
    /// Names changed on this phone, shown at once while the rename is on its way to the ship.
    private(set) var names: [Int: String] = [:]

    init(defaults: UserDefaults = .standard) {
        if let data = defaults.data(forKey: Self.storeKey), let saved = try? JSONDecoder().decode([Int: AvatarSpec].self, from: data) {
            looks = saved
        }
    }

    func set(_ spec: AvatarSpec, for id: Int, defaults: UserDefaults = .standard) {
        looks[id] = spec
        if let data = try? JSONEncoder().encode(looks) { defaults.set(data, forKey: Self.storeKey) }
    }

    func rename(_ id: Int, to name: String) { names[id] = name }

    /// The name to show: this phone's latest rename, else the ship's.
    func name(for crew: CrewInfo) -> String { names[crew.id] ?? crew.name }

    /// The look to draw: this phone's latest, else the ship's, filled in from the id.
    func look(for crew: CrewInfo) -> AvatarSpec {
        (looks[crew.id] ?? crew.avatarSpec ?? AvatarSpec()).resolved(seed: crew.id)
    }
}
