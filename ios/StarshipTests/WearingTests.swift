import Foundation
import Testing
@testable import Starship

/// Slice E: wearing it, saved outfits and the Bridge's morning outfit, from what the ship really sends.
@MainActor
struct WearingTests {
    static let pick = #"""
{"date": "2026-12-08", "day_type": "day_off", "day_label": "Day off", "dress": {"level": "", "label": "", "event": "", "formality": 2}, "warmth": 3, "need_outer": false, "pick": {"pieces": [{"slot": "top", "slot_label": "Top", "item": {"id": 3, "client_id": "", "name": "Blue oxford shirt", "photo": null, "layer": "top", "layer_label": "Tops", "category": "shirt", "category_label": "Shirt", "colours": ["blue"], "warmth": 2, "formality": 4, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}, {"slot": "bottom", "slot_label": "Bottom", "item": {"id": 7, "client_id": "", "name": "Dark jeans", "photo": null, "layer": "bottom", "layer_label": "Bottoms", "category": "jeans", "category_label": "Jeans", "colours": ["denim"], "warmth": 3, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}], "item_ids": [3, 7, 10], "reason": "Your saved “Go-to” · 17° start", "warnings": [], "score": -5.0, "saved": {"id": 1, "name": "Go-to"}}, "alternatives": [], "missing": [], "options": [{"slot": "outer", "slot_label": "Outer layer", "item_ids": [13, 14, 15]}, {"slot": "top", "slot_label": "Top", "item_ids": [5, 1, 2, 4, 3]}, {"slot": "bottom", "slot_label": "Bottom", "item_ids": [7, 9, 8, 6]}, {"slot": "shoes", "slot_label": "Shoes", "item_ids": [10, 11, 12]}], "worn": {"id": 1, "date": "2026-12-08", "item_ids": [3, 7, 10], "outfit_id": null, "source": "pick", "client_id": ""}, "title": "Today", "weather_line": ""}
"""#
    static let saved = #"""
[{"id": 1, "client_id": "", "name": "Go-to", "item_ids": [3, 7, 10], "pieces": [{"slot": "top", "slot_label": "Top", "item": {"id": 3, "client_id": "", "name": "Blue oxford shirt", "photo": null, "layer": "top", "layer_label": "Tops", "category": "shirt", "category_label": "Shirt", "colours": ["blue"], "warmth": 2, "formality": 4, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}, {"slot": "bottom", "slot_label": "Bottom", "item": {"id": 7, "client_id": "", "name": "Dark jeans", "photo": null, "layer": "bottom", "layer_label": "Bottoms", "category": "jeans", "category_label": "Jeans", "colours": ["denim"], "warmth": 3, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}], "ready": true}]
"""#
    static let bridge = #"""
{"date": "2026-12-08", "pick": {"pieces": [{"slot": "top", "slot_label": "Top", "item": {"id": 3, "client_id": "", "name": "Blue oxford shirt", "photo": null, "layer": "top", "layer_label": "Tops", "category": "shirt", "category_label": "Shirt", "colours": ["blue"], "warmth": 2, "formality": 4, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}, {"slot": "bottom", "slot_label": "Bottom", "item": {"id": 7, "client_id": "", "name": "Dark jeans", "photo": null, "layer": "bottom", "layer_label": "Bottoms", "category": "jeans", "category_label": "Jeans", "colours": ["denim"], "warmth": 3, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}], "item_ids": [3, 7, 10], "reason": "Your saved “Go-to” · No forecast yet: dressed for summer", "warnings": [], "score": -6.2, "saved": {"id": 1, "name": "Go-to"}}, "worn": {"id": 1, "date": "2026-12-08", "item_ids": [3, 7, 10], "outfit_id": null, "source": "pick", "client_id": ""}, "dress": {"level": "", "label": "", "event": "", "formality": 2}}
"""#

    @Test func thePickCarriesItsOptionsAndWhatWasWorn() throws {
        let pick = try APIClient.decoder.decode(OutfitPick.self, from: Data(Self.pick.utf8))
        #expect(pick.options?.map(\.slot) == ["outer", "top", "bottom", "shoes"])
        #expect(pick.pick?.saved?.name == "Go-to")
        #expect(pick.worn != nil)
    }

    @Test func savedOutfitsAndTheBridgeOutfitDecode() throws {
        let saved = try APIClient.decoder.decode([SavedOutfit].self, from: Data(Self.saved.utf8))
        #expect(saved.first?.name == "Go-to" && saved.first?.ready == true)
        let outfit = try APIClient.decoder.decode(BridgeOutfit.self, from: Data(Self.bridge.utf8))
        #expect(outfit.pick.isWorn(outfit.worn))
    }

    @Test func wornMeansTheSamePiecesInAnyOrder() {
        let outfit = Outfit(pieces: [], itemIds: [3, 1, 2], reason: "", warnings: [], score: 0)
        #expect(outfit.isWorn(WearRecord(id: nil, date: "2026-12-08", itemIds: [1, 2, 3], source: "pick")))
        #expect(!outfit.isWorn(WearRecord(id: nil, date: "2026-12-08", itemIds: [1, 2], source: "custom")))
        #expect(!outfit.isWorn(nil))
    }

    @Test func theMannequinWearsWhatHeChoseUntilANewDay() throws {
        var pick = try APIClient.decoder.decode(OutfitPick.self, from: Data(Self.pick.utf8))
        let main = try #require(pick.pick)
        #expect(pick.shown == main && pick.wearing == nil)  // wearing the pick: nothing changes
        // He picked the other way to go: it moves up onto the mannequin, and Sasha's pick moves down.
        var other = main
        other.itemIds = [3, 7]
        other.reason = "More relaxed · 17° start"
        other.saved = nil
        pick.alternatives = [other]
        pick.wearing = pick.wearing([7, 3], outfitId: nil, items: [], saved: [], layers: [:])
        pick.worn = WearRecord(id: nil, date: pick.date, itemIds: [7, 3], source: "pick")
        #expect(pick.shown?.itemIds == [3, 7] && pick.shown?.reason == "17° start")
        #expect(pick.others.map(\.itemIds) == [main.itemIds])
        #expect(pick.others.first?.reason.hasPrefix("Sasha's pick") == true)
        // The next morning the ship sends a new pick with nothing worn: back to Sasha's pick.
        pick.worn = nil
        #expect(pick.shown == main)
    }

    @Test func hisOwnOutfitIsBuiltFromTheCloset() throws {
        let pick = try APIClient.decoder.decode(OutfitPick.self, from: Data(Self.pick.utf8))
        let saved = try APIClient.decoder.decode([SavedOutfit].self, from: Data(Self.saved.utf8))
        let items = saved[0].pieces.map(\.item)
        let own = try #require(pick.wearing([7, 3], outfitId: nil, items: items, saved: [], layers: ["top": "Top", "bottom": "Bottom"]))
        #expect(own.pieces.map(\.slot) == ["top", "bottom"] && own.reason == "Your own outfit")
        let look = try #require(pick.wearing([3, 7], outfitId: 1, items: items, saved: saved, layers: [:]))
        #expect(look.saved?.name == "Go-to" && look.reason == "Your saved “Go-to”")
    }

    @Test func theBridgeShowsWhatHesWearing() throws {
        var outfit = try APIClient.decoder.decode(BridgeOutfit.self, from: Data(Self.bridge.utf8))
        #expect(outfit.shown == outfit.pick)
        var other = outfit.pick
        other.itemIds = [3, 7]
        outfit.wearing = other
        outfit.worn = WearRecord(id: nil, date: outfit.date, itemIds: [3, 7], source: "custom")
        #expect(outfit.shown.itemIds == [3, 7])
    }
}
