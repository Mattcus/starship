import Foundation

/// The Wardrobe from `GET /api/v2/wardrobe`: the closet, with the words for every tag. One request; renders from cache.
nonisolated struct WardrobeScreen: Codable, Hashable, Sendable {
    var stylist: CrewInfo?
    var items: [WardrobeItem]
    var removed: [RemovedPiece]
    var counts: WardrobeCounts
    var layers: [String: String]
    var categories: [String: [String: String]]
    var colours: [String: String]
    var seasons: [String: String]
    var statuses: [String: String]
    var weather: WeatherForecast?  // today's Melbourne forecast (slice C); missing in an older cached copy
    var pick: OutfitPick?  // the outfit engine's pick and two alternatives (slice D)
    var saved: [SavedOutfit]?  // outfits Marcus saved and named (slice E)
    var wishlist: [WishlistItem]?  // pieces he wants (slice F)
    var gaps: [WardrobeGap]?  // what the closet is missing, by rules (slice F)
    var lookOptions: [String: [String: String]]?  // how a piece can be drawn on his figure, and the words for it
    var lookKeys: [String: [String]]?  // which of those choices each layer has
    var lookDefaults: [String: [String: [String: String]]]?  // the usual look for each kind of piece
}

nonisolated struct WardrobeCounts: Codable, Hashable, Sendable {
    var total: Int
    var available: Int
    var wash: Int
    var needsTags: Int  // not confirmed yet, including the Stylist's suggestions
    var suggested: Int? = 0  // the Stylist's tags, waiting for Marcus to check (slice B)
    var tagging: Int? = 0  // photos the Stylist will look at in the background
}

nonisolated struct RemovedPiece: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
}

nonisolated struct WardrobeItem: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var clientId: String
    var name: String
    var photo: String?
    var layer: String
    var layerLabel: String
    var category: String
    var categoryLabel: String
    var colours: [String]
    var warmth: Int?
    var formality: Int?
    var rainOk: Bool
    var seasons: [String]
    var comfort: Int?
    var favourite: Bool
    var status: String
    var statusLabel: String
    var tagState: String
    var notes: String
    var suggestedByAi: Bool? = false
    var look: [String: String]?  // how it's drawn on his figure, usual look included
    var lookOwn: [String: String]?  // only what differs from its kind's usual look

    var needsTags: Bool { tagState != "confirmed" }
    var isSuggested: Bool { tagState == "suggested" }
    /// Enough for the outfit engine: layer, kind, warmth and dressiness.
    var isComplete: Bool { !layer.isEmpty && !category.isEmpty && warmth != nil && formality != nil }
    var isAvailable: Bool { status == "available" }
}

// MARK: Writes (all queued, so they work offline)

/// A new piece. The photo is a shrunk JPEG as base64, sent in the same request so an offline add is one write.
nonisolated struct NewWardrobeItem: Codable, Hashable, Sendable {
    var name = ""
    var layer = ""
    var category = ""
    var colours: [String] = []
    var warmth: Int?
    var formality: Int?
    var rainOk = false
    var seasons: [String] = []
    var comfort: Int?
    var favourite = false
    var notes = ""
    var photo = ""
    var clientId = UUID().uuidString
    var look: [String: String] = [:]
}

/// A change to a piece. Only what's set is sent.
nonisolated struct WardrobeItemEdit: Encodable, Sendable {
    var name: String?
    var layer: String?
    var category: String?
    var colours: [String]?
    var warmth: Int?
    var formality: Int?
    var rainOk: Bool?
    var seasons: [String]?
    var comfort: Int?
    var favourite: Bool?
    var status: String?
    var notes: String?
    var look: [String: String]?
    var accept: Bool?  // take the Stylist's suggested tags as they are
}

// MARK: Words, order and the editable copy

enum Wardrobe {
    static let layerOrder = ["top", "bottom", "one_piece", "outer", "shoes", "accessory"]
    nonisolated static let slotOrder = ["outer", "top", "bottom", "one_piece", "shoes"]  // an outfit's pieces, outer layer to shoes (the ship's order)
    static let colourOrder = ["black", "white", "grey", "navy", "blue", "denim", "green", "olive", "brown", "tan", "beige",
                              "cream", "red", "burgundy", "pink", "purple", "yellow", "orange", "pattern"]
    static let seasonOrder = ["summer", "autumn", "winter", "spring"]
    static let statusOrder = ["available", "wash", "lent", "repair"]
    static let statusSymbols = ["available": "checkmark.circle", "wash": "washer", "lent": "person.2", "repair": "wrench.adjustable",
                                "removed": "trash"]
    static let layerSymbols = ["top": "tshirt", "bottom": "figure.walk", "one_piece": "figure.stand", "outer": "cloud.rain",
                               "shoes": "shoe", "accessory": "eyeglasses"]
    static let scales: [(key: String, title: String, low: String, high: String)] = [
        ("warmth", "Warmth", "Light", "Heavy"), ("formality", "Dressiness", "Lounge", "Formal"), ("comfort", "Comfort", "Stiff", "Comfy"),
    ]

    /// The kinds of piece for a layer, in a steady order with "other" last.
    static func categories(_ layer: String, in screen: WardrobeScreen) -> [(key: String, label: String)] {
        (screen.categories[layer] ?? [:]).map { ($0.key, $0.value) }
            .sorted { ($0.key == "other" ? 1 : 0, $0.label) < ($1.key == "other" ? 1 : 0, $1.label) }
    }
}

/// The editable copy behind the piece sheet, for a new piece or an existing one.
struct PieceDraft: Identifiable, Hashable {
    var id: String
    var itemId: Int?
    var name = ""
    var layer = ""
    var category = ""
    var colours: [String] = []
    var warmth: Int?
    var formality: Int?
    var rainOk = false
    var seasons: [String] = []
    var comfort: Int?
    var favourite = false
    var notes = ""
    var status = "available"
    var photo: Data?  // a new photo picked in the sheet (already shrunk)
    var photoPath: String?
    var clientId: String
    var suggested = false  // the Stylist filled these in; saving accepts them
    var look: [String: String] = [:]  // his own look choices; anything not set is the kind's usual

    init(photo: Data? = nil) {
        clientId = UUID().uuidString
        id = clientId
        self.photo = photo
    }

    init(_ item: WardrobeItem) {
        id = "item-\(item.id)"
        itemId = item.id
        name = item.name
        layer = item.layer
        category = item.category
        colours = item.colours
        warmth = item.warmth
        formality = item.formality
        rainOk = item.rainOk
        seasons = item.seasons
        comfort = item.comfort
        favourite = item.favourite
        notes = item.notes
        status = item.status
        photoPath = item.photo
        clientId = item.clientId
        suggested = item.isSuggested
        look = item.lookOwn ?? [:]
    }

    var isNew: Bool { itemId == nil }
    var canSave: Bool { !name.trimmingCharacters(in: .whitespaces).isEmpty || photo != nil || photoPath != nil }

    func scale(_ key: String) -> Int? {
        switch key { case "warmth": warmth; case "formality": formality; default: comfort }
    }

    mutating func setScale(_ key: String, _ value: Int?) {
        switch key { case "warmth": warmth = value; case "formality": formality = value; default: comfort = value }
    }

    var newItem: NewWardrobeItem {
        NewWardrobeItem(name: name.trimmingCharacters(in: .whitespaces), layer: layer, category: category, colours: colours,
                        warmth: warmth, formality: formality, rainOk: rainOk, seasons: seasons, comfort: comfort,
                        favourite: favourite, notes: notes, photo: photo?.base64EncodedString() ?? "", clientId: clientId,
                        look: look)
    }

    var edit: WardrobeItemEdit {
        WardrobeItemEdit(name: name.trimmingCharacters(in: .whitespaces), layer: layer, category: category, colours: colours,
                         warmth: warmth, formality: formality, rainOk: rainOk, seasons: seasons, comfort: comfort,
                         favourite: favourite, status: status, notes: notes, look: look)
    }

    /// The kind's usual look with his own choices on top, as the figure draws it.
    func fullLook(in screen: WardrobeScreen) -> [String: String] {
        (screen.lookDefaults?[layer]?[category] ?? Garment.usual).merging(look) { _, own in own }
    }

    /// How the piece shows straight away, before the ship has it (an optimistic add or edit).
    func preview(in screen: WardrobeScreen, id localId: Int) -> WardrobeItem {
        let complete = !layer.isEmpty && !category.isEmpty && warmth != nil && formality != nil
        let kind = screen.categories[layer]?[category] ?? ""
        return WardrobeItem(id: itemId ?? localId, clientId: clientId, name: name.isEmpty ? (kind.isEmpty ? "New piece" : kind) : name,
                            photo: photoPath, layer: layer, layerLabel: screen.layers[layer] ?? "Not sorted yet", category: category,
                            categoryLabel: kind, colours: colours, warmth: warmth, formality: formality, rainOk: rainOk,
                            seasons: seasons, comfort: comfort, favourite: favourite, status: status,
                            statusLabel: screen.statuses[status] ?? status, tagState: complete ? "confirmed" : "needs_tags", notes: notes,
                            look: fullLook(in: screen), lookOwn: look)
    }
}
