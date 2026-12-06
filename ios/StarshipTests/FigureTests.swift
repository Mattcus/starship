import Foundation
import SwiftUI
import Testing
@testable import Starship

/// The drawn figure: each piece's look, in the shape the ship sends it.
struct FigureTests {
    @Test func lookDefaultsKeepTheShipsKeys() throws {
        let data = Data("""
        {"look_defaults":{"top":{"t_shirt":{"sleeves":"short","neck":"crew","fit":"regular","length":"regular","pattern":"plain"}},
                          "one_piece":{"suit":{"sleeves":"long","neck":"lapel","fit":"regular","length":"regular","pattern":"plain"}}},
         "look_keys":{"top":["sleeves","neck"],"shoes":["pattern"]},
         "look_options":{"neck":{"turtle":"High neck"}}}
        """.utf8)
        struct Part: Decodable {
            let lookDefaults: [String: [String: [String: String]]]
            let lookKeys: [String: [String]]
            let lookOptions: [String: [String: String]]
        }
        let part = try APIClient.decoder.decode(Part.self, from: data)
        #expect(part.lookDefaults["top"]?["t_shirt"]?["sleeves"] == "short")
        #expect(part.lookDefaults["one_piece"]?["suit"]?["neck"] == "lapel")
        #expect(part.lookKeys["shoes"] == ["pattern"])
    }

    private func item(_ layer: String, _ kind: String, colours: [String], look: [String: String]? = nil) -> WardrobeItem {
        WardrobeItem(id: 1, clientId: "c", name: "Piece", photo: nil, layer: layer, layerLabel: "", category: kind, categoryLabel: "",
                     colours: colours, warmth: 3, formality: 3, rainOk: false, seasons: [], comfort: nil, favourite: false,
                     status: "available", statusLabel: "", tagState: "confirmed", notes: "", look: look)
    }

    @Test func ownChoicesWinOverTheUsualLook() {
        let defaults = ["top": ["t_shirt": ["sleeves": "short", "neck": "crew"]]]
        let garment = Garment(item("top", "t_shirt", colours: ["navy"], look: ["sleeves": "long"]), defaults: defaults)
        #expect(garment.value("sleeves") == "long")
        #expect(garment.value("neck") == "crew")
        #expect(garment.value("fit") == "regular")  // the base look fills anything missing
    }

    @Test func aPatternColourDrawsAsAPrint() {
        let garment = Garment(item("top", "shirt", colours: ["pattern", "blue"]))
        #expect(garment.value("pattern") == "print")
        let striped = Garment(item("top", "shirt", colours: ["pattern"], look: ["pattern": "stripes"]))
        #expect(striped.value("pattern") == "stripes")
    }

    @Test func outfitsSortIntoLayers() {
        let outfit = FigureOutfit([item("shoes", "boots", colours: ["brown"]), item("top", "shirt", colours: ["white"]),
                                   item("top", "polo", colours: ["blue"]), item("accessory", "cap", colours: ["red"])])
        #expect(outfit.top?.kind == "shirt")  // the first top wins
        #expect(outfit.shoes?.kind == "boots")
        #expect(outfit.bottom == nil && outfit.outer == nil)
    }

    @Test func exactColoursRoundTrip() {
        #expect(PieceSheet.hex(Color(hex: "#2A3858")) == "#2A3858")
    }

    @Test func draftsSendOnlyTheirOwnChoices() {
        var draft = PieceDraft()
        draft.layer = "top"
        draft.category = "t_shirt"
        draft.look = ["fit": "loose"]
        #expect(draft.edit.look == ["fit": "loose"])
        #expect(draft.newItem.look == ["fit": "loose"])
    }
}
