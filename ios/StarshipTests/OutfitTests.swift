import Foundation
import Testing
@testable import Starship

/// The outfit pick and "How Sasha picks", decoded from what the ship really sends (copied from the backend tests).
@MainActor
struct OutfitTests {
    static let pick = #"""
{"date": "2026-12-07", "day_type": "day_off", "day_label": "Day off", "dress": {"level": "", "label": "", "event": "", "formality": 2}, "warmth": 2, "need_outer": false, "pick": {"pieces": [{"slot": "top", "slot_label": "Top", "item": {"id": 1, "client_id": "", "name": "Navy tee", "photo": null, "layer": "top", "layer_label": "Tops", "category": "t_shirt", "category_label": "T-shirt", "colours": ["navy"], "warmth": 1, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 4, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}, {"slot": "bottom", "slot_label": "Bottom", "item": {"id": 7, "client_id": "", "name": "Dark jeans", "photo": null, "layer": "bottom", "layer_label": "Bottoms", "category": "jeans", "category_label": "Jeans", "colours": ["denim"], "warmth": 3, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}], "item_ids": [1, 7], "reason": "No forecast yet: dressed for summer", "warnings": [], "score": -4.0}, "alternatives": [{"pieces": [{"slot": "top", "slot_label": "Top", "item": {"id": 2, "client_id": "", "name": "White tee", "photo": null, "layer": "top", "layer_label": "Tops", "category": "t_shirt", "category_label": "T-shirt", "colours": ["white"], "warmth": 1, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 4, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}, {"slot": "bottom", "slot_label": "Bottom", "item": {"id": 7, "client_id": "", "name": "Dark jeans", "photo": null, "layer": "bottom", "layer_label": "Bottoms", "category": "jeans", "category_label": "Jeans", "colours": ["denim"], "warmth": 3, "formality": 2, "rain_ok": false, "seasons": [], "comfort": 3, "favourite": false, "status": "available", "status_label": "Ready to wear", "tag_state": "confirmed", "notes": "", "suggested_by_ai": false}}], "item_ids": [2, 7], "reason": "Another way · No forecast yet: dressed for summer", "warnings": [], "score": -4.0}], "missing": [], "title": "Today", "weather_line": ""}
"""#
    static let style = #"""
{"rules": [{"key": "office_formality", "label": "Office days", "description": "How dressy an office day is (1 lounge … 5 formal).", "kind": "scale", "value": 3, "default": 3, "min": 1, "max": 5, "choices": [], "set_by": "", "why": ""}, {"key": "home_formality", "label": "Other days", "description": "How dressy a day at home or off is.", "kind": "scale", "value": 2, "default": 2, "min": 1, "max": 5, "choices": [], "set_by": "", "why": ""}, {"key": "outer_below", "label": "Layer up below", "description": "Add an outer layer when it feels colder than this while you're out (°C).", "kind": "number", "value": 15, "default": 15, "min": 0, "max": 30, "choices": [], "set_by": "", "why": ""}, {"key": "rain_outer_from", "label": "Rain layer from", "description": "Add a rain-friendly layer when the chance of rain while you're out is at least this (%).", "kind": "number", "value": 40, "default": 40, "min": 0, "max": 100, "choices": [], "set_by": "", "why": ""}, {"key": "repeat_days", "label": "Rest worn pieces", "description": "Rank a piece lower if you wore it in the last this many days.", "kind": "number", "value": 3, "default": 3, "min": 0, "max": 14, "choices": [], "set_by": "", "why": ""}, {"key": "comfort_first", "label": "Comfort first", "description": "Always lean towards the comfiest pieces.", "kind": "toggle", "value": false, "default": false, "min": null, "max": null, "choices": [], "set_by": "", "why": ""}, {"key": "colour_mood", "label": "Colours", "description": "Which colours to lean towards.", "kind": "choice", "value": "any", "default": "any", "min": null, "max": null, "choices": [{"key": "any", "label": "Any"}, {"key": "dark", "label": "Darker"}, {"key": "light", "label": "Lighter"}, {"key": "bright", "label": "Brighter"}], "set_by": "", "why": ""}, {"key": "favourite_boost", "label": "Favourites", "description": "How much to favour pieces marked as favourites (0 none … 3 a lot).", "kind": "number", "value": 1, "default": 1, "min": 0, "max": 3, "choices": [], "set_by": "", "why": ""}], "dress": {"events": [{"title": "Dinner at Rosa's", "calendar": "Home", "next_at": "2026-12-08T19:00:00+11:00", "level": "smart", "calendar_level": ""}], "calendars": [{"name": "Work", "role": "day_job", "level": "smart_casual"}], "levels": {"casual": "Casual", "smart_casual": "Smart casual", "smart": "Smart", "formal": "Formal"}}}
"""#

    @Test func thePickDecodes() throws {
        let pick = try APIClient.decoder.decode(OutfitPick.self, from: Data(Self.pick.utf8))
        #expect(pick.pick?.pieces.isEmpty == false && pick.alternatives.count == 1)
        #expect(pick.pick?.pieces.first?.item.name.isEmpty == false)
        #expect(["Today", "Tomorrow"].contains(pick.title))
    }

    @Test func theStyleRulesDecodeWithTheirKinds() throws {
        let style = try APIClient.decoder.decode(StyleScreen.self, from: Data(Self.style.utf8))
        let rules = Dictionary(uniqueKeysWithValues: style.rules.map { ($0.key, $0) })
        #expect(rules["comfort_first"]?.value == .bool(false))
        #expect(rules["colour_mood"]?.value == .text("any") && rules["colour_mood"]?.choices.count == 4)
        #expect(rules["outer_below"]?.value == .int(15) && rules["outer_below"]?.max == 30)
        #expect(StyleSheet.shown(rules["outer_below"]!) == "15°" && StyleSheet.shown(rules["office_formality"]!) == "Smart casual")
        #expect(style.dress.levels["smart"] == "Smart" && style.dress.events.first?.level == "smart")
    }

    @Test func aRuleValueGoesBackAsPlainJSON() throws {
        struct Body: Encodable { let value: StyleValue }
        for (value, text) in [(StyleValue.bool(true), #"{"value":true}"#), (.int(12), #"{"value":12}"#), (.text("dark"), #"{"value":"dark"}"#)] {
            #expect(String(decoding: try JSONEncoder().encode(Body(value: value)), as: UTF8.self) == text)
        }
    }

    @Test func anOlderCachedWardrobeWithoutAPickStillOpens() throws {
        let screen = try APIClient.decoder.decode(WardrobeScreen.self, from: Data("""
        {"stylist":null,"items":[],"removed":[],"counts":{"total":0,"available":0,"wash":0,"needs_tags":0},
         "layers":{},"categories":{},"colours":{},"seasons":{},"statuses":{}}
        """.utf8))
        #expect(screen.pick == nil)
    }
}

struct OutfitReasonTests {
    @Test func anAlternativeDropsTheReasonItShares() {
        #expect(OutfitPickCard.short("A bit dressier · Cool out", main: "Cool out") == "A bit dressier")
        #expect(OutfitPickCard.short("Comfier · Warm", main: "Cool out") == "Comfier · Warm")
    }
}
