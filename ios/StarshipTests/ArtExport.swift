import Foundation
import SwiftUI
import Testing
import UIKit
@testable import Starship

/// Exports every piece of the app's current art as a vector PDF, plus `manifest.json`, for the Illustrator
/// library (`docs/art-assets.md`, `art/tools/build-illustrator-library.jsx`). Skipped unless asked for:
///
///     TEST_RUNNER_STARSHIP_ART_EXPORT=/path/to/art/current xcodebuild test … -only-testing:StarshipTests/ArtExport
///
/// Each entry's file name is the name the finished SVG will have, so the app can find it later.
@MainActor
@Suite struct ArtExport {
    nonisolated static let folder = ProcessInfo.processInfo.environment["STARSHIP_ART_EXPORT"]

    @Test(.enabled(if: folder != nil)) func exportEverything() throws {
        let out = URL(fileURLWithPath: Self.folder!)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        var w = ArtWriter(dir: out)
        try exportIcons(&w)
        try exportBuilding(&w)
        try exportRooms(&w)
        try exportDecor(&w)
        try exportCrew(&w)
        try exportWardrobe(&w)
        try w.finish()
        #expect(w.entries.count > 150)
    }

    // MARK: Icons

    private func exportIcons(_ w: inout ArtWriter) throws {
        w.section("icons", "Icons", "The app icon and the room icons. Room icons show tinted in the room's colour on name plates, lists and menus. Custom icons are best finished in Apple's SF Symbols app (see docs/art-assets.md).")
        w.group("App icon", "There's no app icon yet. Draw it in layers (background plus 1–4 foreground layers) for Apple's Icon Composer.")
        try w.empty("app-icon", name: "App icon", size: CGSize(width: 1024, height: 1024), note: "Empty: no icon yet.")
        w.group("Room icons", "Apple's built-in symbols today, tinted with each room's colour.")
        for key in RoomArt.keys {
            let colour = Color(hex: Rooms.colour[key])
            try w.view("icon-room-\(key)", name: "\(RoomArt.name(for: key)) icon", size: CGSize(width: 128, height: 128),
                       note: "Today: SF Symbol \"\(RoomArt.symbol(for: key))\".") {
                Image(systemName: RoomArt.symbol(for: key)).font(.system(size: 84, weight: .bold)).foregroundStyle(colour)
            }
        }
        let names = (try? String(contentsOf: w.dir.appendingPathComponent("symbols.txt"), encoding: .utf8))?
            .split(separator: "\n").map(String.init).filter { UIImage(systemName: $0) != nil } ?? []
        if !names.isEmpty {
            w.group("Built-in icons (reference)", "Every Apple symbol the app uses. Suggest keeping these and only replacing the ones with character.")
            let columns = 12, cell = CGSize(width: 96, height: 88)
            let rows = (names.count + columns - 1) / columns
            try w.view("ref-icons-builtin", name: "All built-in icons used (\(names.count))",
                       size: CGSize(width: cell.width * CGFloat(columns), height: cell.height * CGFloat(rows)),
                       note: "Reference only.", role: .reference) {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(0..<rows, id: \.self) { row in
                        HStack(spacing: 0) {
                            ForEach(0..<columns, id: \.self) { column in
                                let index = row * columns + column
                                VStack(spacing: 6) {
                                    if index < names.count {
                                        Image(systemName: names[index]).font(.system(size: 30)).foregroundStyle(.white).frame(height: 40)
                                        Text(names[index]).font(.system(size: 7)).foregroundStyle(.white.opacity(0.7)).lineLimit(2)
                                            .multilineTextAlignment(.center)
                                    }
                                }
                                .frame(width: cell.width, height: cell.height)
                            }
                        }
                    }
                }
                .background(Theme.Palette.background)
            }
        }
    }

    // MARK: Building

    private func exportBuilding(_ w: inout ArtWriter) throws {
        w.section("building", "The building", "The turning drum the rooms sit in. The app stretches these to fit, so keep them simple and even.")
        w.group("Hull pieces", "The coloured light lines take the room's colour from the app.")
        try w.view("building-roof", name: "Roof", size: CGSize(width: 900, height: 90),
                   note: "The rim over the drum. The vents slide as it turns (drawn by the app).") {
            Roof(turn: 0, sides: 13)
        }
        try w.view("building-hull-band", name: "Hull band", size: CGSize(width: 400, height: 28),
                   note: "Above each room. The light line takes the room's colour.") {
            HullBand(colour: Color(hex: Rooms.colour["bridge"]), lit: true)
        }
        try w.view("building-divider", name: "Divider", size: CGSize(width: 14, height: 600),
                   note: "Between neighbouring rooms.") { HullDivider() }
        try w.view("building-nameplate", name: "Name plate", size: CGSize(width: 400, height: 52),
                   note: "The icon and room name are added by the app: draw the plate only.") {
            Nameplate(room: Rooms.summary("bridge"), colour: Color(hex: Rooms.colour["bridge"]))
        }
        w.group("How it fits together", "Reference only.")
        try w.view("ref-building-section", name: "A whole section", size: CGSize(width: 340, height: 560),
                   note: "Hull band, dividers, room, name plate (a picture, for reference).", role: .reference, raster: true) {
            BuildingSection(room: Rooms.summary("bridge"), dayPart: .day, parallax: 0, isFront: true)
        }
    }

    // MARK: Rooms

    static let roomSize = CGSize(width: 400, height: 600)

    private func exportRooms(_ w: inout ArtWriter) throws {
        let size = Self.roomSize
        let back = BackWall(size: size, parallax: 0).rect
        w.section("rooms", "Rooms", "Every room is a box seen from the front, drawn at the same size. Keep the back wall, the furniture and the lights separate: the back wall slides as the carousel turns. The template shows the vanishing lines and the spots to keep clear.")
        try w.canvas("template-room", name: "Room template", size: size, note: "Guides only.", role: .template) { c, size in
            RoomGuides.paint(c, size: size)
        }
        w.group("Shared", "One empty room shell used by every room.")
        try w.canvas("room-shell", name: "Room shell", size: size, note: "Ceiling, side walls, floor and back wall, no pattern or lights.",
                     template: "template-room", symbol: true) { c, size in
            RoomInteriorView.paintShell(c, size: size, back: back, colour: .white, glow: 0, key: "", parts: [.surfaces])
        }
        for key in RoomArt.keys {
            let colour = Color(hex: Rooms.colour[key])
            w.group(RoomArt.name(for: key), "Room colour \(Rooms.colour[key] ?? ""): accents and light strips take it.")
            try w.canvas("room-\(key)-backwall", name: "\(RoomArt.name(for: key)) back wall", size: size,
                         note: "The back wall's pattern only (inside the back-wall box).", template: "template-room", symbol: true) { c, size in
                RoomInteriorView.paintShell(c, size: size, back: back, colour: colour, glow: 1, key: key, parts: [.pattern])
            }
            try w.canvas("room-\(key)-furniture", name: "\(RoomArt.name(for: key)) furniture", size: size,
                         note: "All of the room's furniture. Keep the front-right crew spot and the two decoration spots clear."
                            + (key == "navigation" ? " The projection's fade shows solid here; the app fades it." : ""),
                         template: "template-room", symbol: true) { c, size in
                Furniture.draw(key, in: Sketch(context: c, size: size, back: back, accent: colour, glow: 1))
            }
            try w.canvas("ref-room-\(key)-lights", name: "\(RoomArt.name(for: key)) lights", size: size,
                         note: "Soft glows the app draws in the room's colour (a picture, for reference).", role: .reference, raster: true) { c, size in
                RoomInteriorView.paintShell(c, size: size, back: back, colour: colour, glow: 1, key: key, parts: [.lights])
            }
            w.mix("mix-room-\(key)", name: "\(RoomArt.name(for: key)): all together", size: size,
                  layers: ["room-shell", "room-\(key)-backwall", "ref-room-\(key)-lights", "room-\(key)-furniture"],
                  note: "Live preview: updates as you edit the pieces.")
        }
    }

    // MARK: Decorations

    private func exportDecor(_ w: inout ArtWriter) throws {
        let size = Self.roomSize
        let back = BackWall(size: size, parallax: 0).rect
        let accent = Color(hex: Rooms.colour["studio"])
        w.section("decor", "Decorations", "Trophy rewards placed in any room, front left or back right (smaller at the back). Drawn here front and centre at room scale. Glowing parts take the room's colour (purple here).")
        w.group("Decorations", "")
        for (key, name) in [("plant", "Plant"), ("lamp", "Lamp"), ("rug", "Rug"), ("trophy", "Trophy"), ("globe", "Globe"),
                            ("beanbag", "Beanbag"), ("tank", "Fish tank"), ("neon", "Neon sign")] {
            try w.canvas("decor-\(key)", name: name, size: size, note: "Key \"\(key)\".", template: "template-room", symbol: true) { c, size in
                Decor.draw(key, u: 0.5, t: 0.62, in: Sketch(context: c, size: size, back: back, accent: accent, glow: 1))
            }
        }
    }

    // MARK: Crew

    static let crewSize = CGSize(width: 400, height: 400)

    private func exportCrew(_ w: inout ArtWriter) throws {
        let size = Self.crewSize
        w.section("crew", "Crew", "Every part sits on the same square, lined up so the parts stack. The app recolours skin, hair, tops and backgrounds, so each shape is drawn once in its key colour (see the swatches). Hair and hats must fit all four head shapes: the template shows them.")
        try w.canvas("template-crew", name: "Crew template", size: size, note: "Guides only.", role: .template) { c, size in
            CrewGuides.paint(c, size: size)
        }
        func part(_ file: String, _ name: String, _ layers: Set<AvatarLayer>, note: String = "",
                  expression: AvatarExpression = .neutral, backdrop: Color? = nil, _ change: (inout AvatarSpec) -> Void = { _ in }) throws {
            var spec = Crew.base
            change(&spec)
            try w.canvas(file, name: name, size: size, note: note, template: "template-crew", symbol: true) { c, size in
                var context = c
                AvatarPainter(spec: spec, expression: expression, backdrop: backdrop, layers: layers).paint(&context, side: size.width)
            }
        }
        w.group("Base", "")
        try part("crew-backdrop", "Backdrop circle", [.backdrop], note: "Recoloured: the crew member's colour or a chosen background.",
                 backdrop: Color(hex: Theme.Avatar.backgrounds["night"]))
        try part("crew-neck", "Neck", [.neck], note: "Skin colour.")
        try part("crew-nose", "Nose", [.nose])
        try part("crew-cheeks-happy", "Cheeks (happy)", [.cheeks], note: "Only when happy, and not with a beard.", expression: .happy)
        w.group("Head shapes", "Each includes the ears. Skin colour.")
        for (key, label) in AvatarPart.face.options {
            try part("crew-head-\(key)", "Head: \(label)", [.head, .ears]) { $0.face = key }
        }
        w.group("Tops", "Shoulders and neckline. Top colour (the uniform's trim stays gold).")
        for (key, label) in AvatarPart.collar.options {
            try part("crew-top-\(key)", "Top: \(label)\(AvatarPart.collar.isReward(key) ? " (trophy)" : "")", [.top]) { $0.collar = key }
        }
        w.group("Hair", "Hair colour. Bob, long and afro also have a piece behind the head.")
        for (key, label) in AvatarPart.hair.options where key != "none" {
            if ["afro", "long", "bob"].contains(key) {
                try part("crew-hair-\(key)-back", "Hair: \(label) (behind)", [.hairBack]) { $0.hair = key }
            }
            try part("crew-hair-\(key)-front", "Hair: \(label)", [.hairFront]) { $0.hair = key }
        }
        w.group("Eyes", "Each eye style in all four expressions.")
        for (key, label) in AvatarPart.eyes.options {
            for expression in AvatarExpression.allCases {
                try part("crew-eyes-\(key)-\(expression.rawValue)", "Eyes: \(label), \(expression.label.lowercased())", [.eyes],
                         expression: expression) { $0.eyes = key }
            }
        }
        w.group("Brows", "Hair colour. The app moves and tilts them for each expression.")
        for (key, label) in AvatarPart.brows.options {
            try part("crew-brows-\(key)", "Brows: \(label)", [.brows]) { $0.brows = key }
        }
        w.group("Mouths", "One per expression.")
        for expression in AvatarExpression.allCases {
            try part("crew-mouth-\(expression.rawValue)", "Mouth: \(expression.label.lowercased())", [.mouth], expression: expression)
        }
        w.group("Facial hair", "Hair colour.")
        for (key, label) in AvatarPart.facialHair.options where key != "none" {
            let layer: AvatarLayer = key == "moustache" ? .moustache : key == "goatee" ? .goatee : .beard
            try part("crew-facialhair-\(key)", "Facial hair: \(label)", [layer]) { $0.facialHair = key }
        }
        w.group("Eyewear", "")
        for (key, label) in AvatarPart.eyewear.options where key != "none" {
            try part("crew-eyewear-\(key)", "Eyewear: \(label)\(AvatarPart.eyewear.isReward(key) ? " (trophy)" : "")", [.eyewear]) { $0.eyewear = key }
        }
        w.group("Headwear", "Caps, beanies and berets take the top colour. Hats sit over the hair.")
        for (key, label) in AvatarPart.headwear.options where key != "none" {
            try part("crew-headwear-\(key)", "Headwear: \(label)\(AvatarPart.headwear.isReward(key) ? " (trophy)" : "")", [.headwear]) { $0.headwear = key }
        }
        w.group("Mix and match", "Live previews built from the pieces above: edit a piece and every preview using it updates.")
        for (index, look) in Crew.mixes.enumerated() {
            w.mix("mix-crew-\(index + 1)", name: look.name, size: size, layers: look.layers, note: "Live preview.")
        }
    }

    // MARK: Wardrobe

    static let figureWidth: CGFloat = 300

    private func exportWardrobe(_ w: inout ArtWriter) throws {
        let s = Self.figureWidth
        let size = CGSize(width: s, height: s * FigurePainter.height)
        w.section("wardrobe", "Wardrobe", "The mannequin and each kind of clothing, on the same tall board so they stack. The app colours each piece (blue here) and adds patterns, fit and length, so the look options below are drawn from the same pieces.")
        try w.canvas("template-wardrobe", name: "Wardrobe template", size: size, note: "Guides only.", role: .template) { c, size in
            var faint = c
            faint.opacity = 0.3
            FigurePainter(c: faint, s: size.width, outfit: FigureOutfit([])).paint()
        }
        func piece(_ file: String, _ name: String, layer: String, kind: String, look: [String: String] = [:], note: String = "",
                   role: ArtRole = .art) throws {
            let item = Wardrobe.item(layer: layer, kind: kind, look: look)
            try w.canvas(file, name: name, size: size, note: note, role: role, template: "template-wardrobe", symbol: role == .art) { c, size in
                FigurePainter(c: c, s: size.width, outfit: FigureOutfit([item]), mannequin: false).paint()
            }
        }
        w.group("Mannequin", "Smooth and faceless, with plain base clothes when nothing is worn.")
        try w.canvas("wardrobe-mannequin", name: "Mannequin", size: size, note: "", symbol: true) { c, size in
            FigurePainter(c: c, s: size.width, outfit: FigureOutfit([])).paint()
        }
        for (layer, title) in Wardrobe.layers {
            w.group(title, "Each kind in its usual look.")
            for (kind, label) in Wardrobe.kinds[layer] ?? [] {
                try piece("wardrobe-\(layer.replacingOccurrences(of: "_", with: "-"))-\(kind.replacingOccurrences(of: "_", with: "-"))",
                          label, layer: layer, kind: kind)
            }
        }
        w.group("Look options", "How sleeves, necklines, fit, length and patterns change a piece. Reference: the app applies these.")
        for value in ["none", "short", "long"] {
            try piece("ref-wardrobe-sleeves-\(value)", "Sleeves: \(value)", layer: "top", kind: "long_sleeve", look: ["sleeves": value], role: .reference)
        }
        for value in ["crew", "v", "collar", "turtle"] {
            try piece("ref-wardrobe-neck-\(value)", "Top neckline: \(value)", layer: "top", kind: "long_sleeve", look: ["neck": value], role: .reference)
        }
        for value in ["collar", "hood", "lapel", "v"] {
            try piece("ref-wardrobe-outer-neck-\(value)", "Outer neckline: \(value)", layer: "outer", kind: "jacket", look: ["neck": value], role: .reference)
        }
        for value in ["slim", "regular", "loose"] {
            try piece("ref-wardrobe-fit-\(value)", "Fit: \(value)", layer: "top", kind: "long_sleeve", look: ["fit": value], role: .reference)
        }
        for value in ["short", "regular", "long"] {
            try piece("ref-wardrobe-length-\(value)", "Length: \(value)", layer: "bottom", kind: "trousers", look: ["length": value], role: .reference)
        }
        for value in ["plain", "stripes", "check", "print"] {
            try piece("ref-wardrobe-pattern-\(value)", "Pattern: \(value)", layer: "top", kind: "t_shirt", look: ["pattern": value], role: .reference)
        }
        w.group("Mix and match", "Live previews built from the pieces above.")
        for (index, mix) in Wardrobe.mixes.enumerated() {
            w.mix("mix-wardrobe-\(index + 1)", name: mix.name, size: size, layers: mix.layers, note: "Live preview.")
        }
    }
}

// MARK: - The data the export draws from

private enum Rooms {
    /// The rooms' colours, as the ship seeds them (backend/app/rooms.py).
    static let colour: [String: String] = [
        "bridge": "#F5B83D", "navigation": "#3DA5F5", "studio": "#B05CF5", "comms": "#F55C9B", "shuttle": "#5CF5C8",
        "vault": "#F5D65C", "gym": "#F5733D", "kitchen": "#8CD64B", "wardrobe": "#D65CF5", "quarters": "#F59B5C",
        "rec": "#5C7CF5", "observatory": "#7C5CF5", "library": "#5CB8F5",
    ]

    static func summary(_ key: String) -> RoomSummary {
        let json = """
        {"key": "\(key)", "name": "\(RoomArt.name(for: key))", "position": 0, "state": "on",
         "theme": {"colour": "\(colour[key] ?? "#FFFFFF")", "art": "placeholder"}}
        """
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try! decoder.decode(RoomSummary.self, from: Data(json.utf8))
    }
}

private enum Crew {
    /// The look every part is drawn on: plain, so each part shows clearly.
    static var base: AvatarSpec {
        var spec = AvatarSpec()
        spec.skin = "s3"; spec.face = "oval"; spec.hair = "none"; spec.hairColor = "brown"; spec.eyes = "round"
        spec.brows = "straight"; spec.eyewear = "none"; spec.facialHair = "none"; spec.headwear = "none"
        spec.collar = "crew"; spec.collarColor = "teal"; spec.background = "night"
        return spec
    }

    static let mixes: [(name: String, layers: [String])] = [
        ("Oval, short hair, neutral", ["crew-backdrop", "crew-top-crew", "crew-neck", "crew-head-oval", "crew-eyes-round-neutral",
                                       "crew-brows-straight", "crew-nose", "crew-mouth-neutral", "crew-hair-short-front"]),
        ("Round, long hair, glasses, happy", ["crew-backdrop", "crew-hair-long-back", "crew-top-vneck", "crew-neck", "crew-head-round",
                                              "crew-cheeks-happy", "crew-eyes-almond-happy", "crew-brows-arched", "crew-nose",
                                              "crew-mouth-happy", "crew-hair-long-front", "crew-eyewear-round"]),
        ("Square, beard, beanie, focused", ["crew-backdrop", "crew-top-hoodie", "crew-neck", "crew-head-square",
                                            "crew-facialhair-beard", "crew-eyes-sleepy-focused", "crew-brows-thick", "crew-nose",
                                            "crew-mouth-focused", "crew-hair-buzz-front", "crew-headwear-beanie"]),
        ("Long, afro, captain's hat, surprised", ["crew-backdrop", "crew-hair-afro-back", "crew-top-jacket", "crew-neck",
                                                  "crew-head-long", "crew-eyes-wide-surprised", "crew-brows-thin", "crew-nose",
                                                  "crew-mouth-surprised", "crew-hair-afro-front", "crew-headwear-captain"]),
    ]
}

private enum Wardrobe {
    static let layers: [(String, String)] = [("top", "Tops"), ("bottom", "Bottoms"), ("one_piece", "One-pieces"),
                                             ("outer", "Outer layers"), ("shoes", "Shoes")]
    /// The kinds the ship knows (backend/app/wardrobe.py CATEGORIES); accessories aren't drawn on the figure.
    static let kinds: [String: [(String, String)]] = [
        "top": [("t_shirt", "T-shirt"), ("shirt", "Shirt"), ("polo", "Polo"), ("long_sleeve", "Long sleeve"), ("jumper", "Jumper"),
                ("hoodie", "Hoodie"), ("singlet", "Singlet"), ("other", "Other top")],
        "bottom": [("jeans", "Jeans"), ("trousers", "Trousers"), ("chinos", "Chinos"), ("shorts", "Shorts"),
                   ("trackpants", "Trackpants"), ("other", "Other bottoms")],
        "one_piece": [("overalls", "Overalls"), ("jumpsuit", "Jumpsuit"), ("suit", "Suit"), ("other", "Other one-piece")],
        "outer": [("jacket", "Jacket"), ("coat", "Coat"), ("raincoat", "Raincoat"), ("blazer", "Blazer"), ("vest", "Vest"),
                  ("other", "Other layer")],
        "shoes": [("sneakers", "Sneakers"), ("runners", "Runners"), ("boots", "Boots"), ("dress_shoes", "Dress shoes"),
                  ("sandals", "Sandals"), ("other", "Other shoes")],
    ]
    /// Each kind's usual look (backend/app/wardrobe.py _KIND_LOOK).
    static let usual: [String: [String: [String: String]]] = [
        "top": ["t_shirt": ["sleeves": "short"], "shirt": ["neck": "collar"], "polo": ["sleeves": "short", "neck": "collar"],
                "hoodie": ["neck": "hood", "fit": "loose"], "singlet": ["sleeves": "none"], "other": ["sleeves": "short"]],
        "bottom": ["shorts": ["length": "short"], "trackpants": ["fit": "loose"]],
        "one_piece": ["overalls": ["sleeves": "none"], "jumpsuit": ["neck": "collar"], "suit": ["neck": "lapel"]],
        "outer": ["jacket": ["neck": "collar"], "coat": ["neck": "collar", "length": "long"], "raincoat": ["neck": "hood"],
                  "blazer": ["neck": "lapel", "fit": "slim"], "vest": ["sleeves": "none", "neck": "v"], "other": ["neck": "collar"]],
    ]

    static func item(layer: String, kind: String, look: [String: String]) -> WardrobeItem {
        let full = Garment.usual.merging(usual[layer]?[kind] ?? [:]) { _, own in own }.merging(look) { _, own in own }
        let body: [String: Any] = [
            "id": 1, "client_id": "art", "name": kind, "layer": layer, "layer_label": layer, "category": kind,
            "category_label": kind, "colours": ["blue"], "rain_ok": false, "seasons": [], "favourite": false,
            "status": "available", "status_label": "", "tag_state": "confirmed", "notes": "", "look": full,
        ]
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try! decoder.decode(WardrobeItem.self, from: JSONSerialization.data(withJSONObject: body))
    }

    static let mixes: [(name: String, layers: [String])] = [
        ("T-shirt, jeans, sneakers", ["wardrobe-mannequin", "wardrobe-shoes-sneakers", "wardrobe-bottom-jeans", "wardrobe-top-t-shirt"]),
        ("Shirt, chinos, blazer, dress shoes", ["wardrobe-mannequin", "wardrobe-shoes-dress-shoes", "wardrobe-bottom-chinos",
                                                "wardrobe-top-shirt", "wardrobe-outer-blazer"]),
        ("Hoodie, trackpants, runners", ["wardrobe-mannequin", "wardrobe-shoes-runners", "wardrobe-bottom-trackpants", "wardrobe-top-hoodie"]),
    ]
}

// MARK: - Guides

/// The room template: the back wall, vanishing lines, depth lines, and the spots to keep clear.
private enum RoomGuides {
    static let guide = Color(red: 0.1, green: 0.8, blue: 0.95)
    static let keepClear = Color(red: 0.95, green: 0.3, blue: 0.5)

    static func paint(_ c: GraphicsContext, size: CGSize) {
        let back = BackWall(size: size, parallax: 0).rect
        let k = Sketch(context: c, size: size, back: back, accent: guide, glow: 1)
        let vanish = CGPoint(x: back.midX, y: back.midY)
        func line(_ a: CGPoint, _ b: CGPoint, _ colour: Color, dash: [CGFloat] = []) {
            var p = Path(); p.move(to: a); p.addLine(to: b)
            c.stroke(p, with: .color(colour), style: StrokeStyle(lineWidth: 1, dash: dash))
        }
        func label(_ text: String, at point: CGPoint, _ colour: Color) {
            c.draw(Text(text).font(.system(size: 9, weight: .semibold)).foregroundStyle(colour), at: point)
        }
        c.stroke(Path(back), with: .color(guide), lineWidth: 1.5)
        for corner in [CGPoint.zero, CGPoint(x: size.width, y: 0), CGPoint(x: 0, y: size.height), CGPoint(x: size.width, y: size.height)] {
            line(corner, vanish, guide.opacity(0.5), dash: [4, 4])
        }
        for t in [0.25, 0.5, 0.75] as [CGFloat] {
            let y = k.floorY(t)
            line(CGPoint(x: k.floorX(0, t), y: y), CGPoint(x: k.floorX(1, t), y: y), guide.opacity(0.35), dash: [2, 4])
            label("depth \(t)", at: CGPoint(x: k.floorX(0, t) + 26, y: y - 6), guide.opacity(0.7))
        }
        label("vanishing point", at: CGPoint(x: vanish.x, y: vanish.y + 10), guide)
        label("back wall", at: CGPoint(x: back.midX, y: back.maxY - 8), guide)
        // The live display on the back wall (RoomInteriorView)
        let display = CGRect(x: back.midX - back.width * 0.45, y: back.minY + back.height * 0.06,
                             width: back.width * 0.9, height: back.height * 0.58)
        c.stroke(Path(roundedRect: display, cornerRadius: 8), with: .color(keepClear), style: StrokeStyle(lineWidth: 1.2, dash: [6, 3]))
        label("KEEP CLEAR: live display", at: CGPoint(x: display.midX, y: display.midY), keepClear)
        // The crew member, front right
        let crew = size.width * 0.14 * 1.5
        let spot = CGRect(x: size.width * 0.82 - crew / 2, y: size.height * 0.85 - crew * 0.8, width: crew, height: crew)
        c.stroke(Path(ellipseIn: spot), with: .color(keepClear), style: StrokeStyle(lineWidth: 1.2, dash: [6, 3]))
        label("KEEP CLEAR: crew", at: CGPoint(x: spot.midX, y: spot.minY - 8), keepClear)
        // Decoration spots
        for (index, place) in Decor.spots.enumerated() {
            let x = k.floorX(place.u, place.t), y = k.floorY(place.t), r = 26 * k.scale(place.t)
            c.stroke(Path(ellipseIn: CGRect(x: x - r, y: y - r * 2, width: r * 2, height: r * 2)), with: .color(keepClear),
                     style: StrokeStyle(lineWidth: 1, dash: [3, 3]))
            label(index == 0 ? "decoration: front left" : "decoration: back right", at: CGPoint(x: x + (index == 0 ? 34 : -34), y: y - r * 2 - 8), keepClear)
        }
    }
}

/// The crew template: a faint plain bust, all four head outlines, and the centre line.
private enum CrewGuides {
    static func paint(_ c: GraphicsContext, size: CGSize) {
        let s = size.width
        var faint = c
        faint.opacity = 0.22
        AvatarPainter(spec: Crew.base, expression: .neutral, backdrop: nil,
                      layers: [.top, .neck, .ears, .head, .eyes, .brows, .nose, .mouth]).paint(&faint, side: s)
        let heads: [(String, CGRect, Color)] = [
            ("oval", CGRect(x: 0.31, y: 0.20, width: 0.38, height: 0.47), Color(red: 0.1, green: 0.8, blue: 0.95)),
            ("round", CGRect(x: 0.29, y: 0.23, width: 0.42, height: 0.43), Color(red: 0.95, green: 0.3, blue: 0.5)),
            ("square", CGRect(x: 0.30, y: 0.21, width: 0.40, height: 0.45), Color(red: 0.95, green: 0.75, blue: 0.2)),
            ("long", CGRect(x: 0.32, y: 0.17, width: 0.36, height: 0.51), Color(red: 0.4, green: 0.9, blue: 0.4)),
        ]
        for (index, (name, unit, colour)) in heads.enumerated() {
            let r = CGRect(x: unit.minX * s, y: unit.minY * s, width: unit.width * s, height: unit.height * s)
            let path = name == "square" ? Path(roundedRect: r, cornerRadius: 0.12 * s, style: .continuous) : Path(ellipseIn: r)
            c.stroke(path, with: .color(colour), style: StrokeStyle(lineWidth: 1, dash: [5, 3]))
            c.draw(Text(name).font(.system(size: 9, weight: .semibold)).foregroundStyle(colour),
                   at: CGPoint(x: 0.08 * s, y: 0.06 * s + CGFloat(index) * 12))
        }
        var centre = Path(); centre.move(to: CGPoint(x: s / 2, y: 0)); centre.addLine(to: CGPoint(x: s / 2, y: s))
        c.stroke(centre, with: .color(.white.opacity(0.25)), style: StrokeStyle(lineWidth: 0.5, dash: [2, 4]))
    }
}

// MARK: - Writing the files

enum ArtRole: String, Codable { case art, reference, template, mix }

struct ArtEntry: Codable {
    var file: String            // the artboard's name, and the finished SVG's name
    var role: ArtRole
    var section: String
    var group: String
    var name: String
    var note: String
    var width: Double
    var height: Double
    var template: String?       // a guide to lay over it
    var symbol: Bool            // shared as an Illustrator symbol, so the mixes update live
    var layers: [String]?       // for mixes: the pieces, back to front
    var format = "pdf"          // pdf (vector) or png (a picture, for soft glows only)
}

struct ArtSection: Codable { var key: String; var title: String; var note: String; var groups: [ArtGroup] }
struct ArtGroup: Codable { var title: String; var note: String; var entries: [ArtEntry] }

@MainActor
struct ArtWriter {
    let dir: URL
    var sections: [ArtSection] = []
    var entries: [ArtEntry] { sections.flatMap { $0.groups.flatMap(\.entries) } }

    mutating func section(_ key: String, _ title: String, _ note: String) {
        sections.append(ArtSection(key: key, title: title, note: note, groups: []))
    }

    mutating func group(_ title: String, _ note: String) {
        sections[sections.count - 1].groups.append(ArtGroup(title: title, note: note, entries: []))
    }

    private mutating func add(_ entry: ArtEntry) {
        if sections[sections.count - 1].groups.isEmpty { group("", "") }
        let s = sections.count - 1, g = sections[s].groups.count - 1
        sections[s].groups[g].entries.append(entry)
    }

    private func entry(_ file: String, _ name: String, _ size: CGSize, _ note: String, _ role: ArtRole, _ template: String?,
                       _ symbol: Bool) -> ArtEntry {
        ArtEntry(file: file, role: role, section: sections.last?.key ?? "", group: sections.last?.groups.last?.title ?? "",
                 name: name, note: note, width: size.width, height: size.height, template: template, symbol: symbol, layers: nil)
    }

    mutating func canvas(_ file: String, name: String, size: CGSize, note: String, role: ArtRole = .art, template: String? = nil,
                         symbol: Bool = false, raster: Bool = false, draw: @escaping (GraphicsContext, CGSize) -> Void) throws {
        var e = entry(file, name, size, note, role, template, symbol)
        if raster {
            let renderer = ImageRenderer(content: Canvas { context, size in draw(context, size) }.frame(width: size.width, height: size.height))
            renderer.scale = 2
            guard let png = renderer.uiImage?.pngData() else { throw CocoaError(.fileWriteUnknown) }
            try png.write(to: dir.appendingPathComponent("\(file).png"))
            e.format = "png"
        } else {
            try render(Canvas { context, size in draw(context, size) }, size: size, file: file)
        }
        add(e)
    }

    mutating func view<V: View>(_ file: String, name: String, size: CGSize, note: String, role: ArtRole = .art, raster: Bool = false,
                                @ViewBuilder content: () -> V) throws {
        var e = entry(file, name, size, note, role, nil, false)
        if raster {
            let renderer = ImageRenderer(content: content().frame(width: size.width, height: size.height).environment(\.colorScheme, .dark))
            renderer.scale = 2
            guard let png = renderer.uiImage?.pngData() else { throw CocoaError(.fileWriteUnknown) }
            try png.write(to: dir.appendingPathComponent("\(file).png"))
            e.format = "png"
        } else {
            try render(content(), size: size, file: file)
        }
        add(e)
    }

    mutating func empty(_ file: String, name: String, size: CGSize, note: String) throws {
        try render(Color.clear, size: size, file: file)
        add(entry(file, name, size, note, .art, nil, false))
    }

    mutating func mix(_ file: String, name: String, size: CGSize, layers: [String], note: String) {
        var e = entry(file, name, size, note, .mix, nil, false)
        e.layers = layers
        add(e)
    }

    private func render<V: View>(_ view: V, size: CGSize, file: String) throws {
        let renderer = ImageRenderer(content: view.frame(width: size.width, height: size.height).environment(\.colorScheme, .dark))
        let url = dir.appendingPathComponent("\(file).pdf")
        var made = false
        renderer.render { rendered, draw in
            var box = CGRect(origin: .zero, size: rendered)
            guard let pdf = CGContext(url as CFURL, mediaBox: &box, nil) else { return }
            pdf.beginPDFPage(nil)
            draw(pdf)
            pdf.endPDFPage()
            pdf.closePDF()
            made = true
        }
        if !made { throw CocoaError(.fileWriteUnknown) }
    }

    func finish() throws {
        struct Swatch: Codable { var group: String; var name: String; var hex: String }
        func hex(_ colour: Color) -> String {
            var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
            UIColor(colour).getRed(&r, green: &g, blue: &b, alpha: &a)
            return String(format: "#%02X%02X%02X", Int(round(r * 255)), Int(round(g * 255)), Int(round(b * 255)))
        }
        var swatches: [Swatch] = []
        let base = Crew.base
        swatches += [
            Swatch(group: "Crew key colours (the app recolours these)", name: "Skin", hex: Theme.Avatar.skins[base.skin!]!),
            Swatch(group: "Crew key colours (the app recolours these)", name: "Hair", hex: Theme.Avatar.hair[base.hairColor!]!),
            Swatch(group: "Crew key colours (the app recolours these)", name: "Top", hex: Theme.Avatar.cloth[base.collarColor!]!),
            Swatch(group: "Crew key colours (the app recolours these)", name: "Backdrop", hex: Theme.Avatar.backgrounds["night"]!),
        ]
        for (name, colour) in [("Ink", Theme.Avatar.ink), ("Eye white", Theme.Avatar.eyeWhite), ("Mouth", Theme.Avatar.mouth),
                               ("Blush", Theme.Avatar.blush), ("Trim (gold)", Theme.Avatar.trim), ("Visor", Theme.Avatar.visor),
                               ("Jewel", Theme.Avatar.jewel)] {
            swatches.append(Swatch(group: "Crew fixed colours", name: name, hex: hex(colour)))
        }
        for (table, title) in [(Theme.Avatar.skins, "Crew skin tones"), (Theme.Avatar.hair, "Crew hair colours"),
                               (Theme.Avatar.cloth, "Crew top colours"), (Theme.Avatar.backgrounds, "Crew backgrounds")] {
            for key in table.keys.sorted() { swatches.append(Swatch(group: title, name: key, hex: table[key]!)) }
        }
        for key in RoomArt.keys { swatches.append(Swatch(group: "Room colours", name: RoomArt.name(for: key), hex: Rooms.colour[key]!)) }
        for (name, colour) in [("Wall", Theme.Palette.wall), ("Wall shade", Theme.Palette.wallShade), ("Ceiling", Theme.Palette.ceiling),
                               ("Floor", Theme.Palette.floor), ("Furniture", Theme.Palette.furniture), ("Furniture top", Theme.Palette.furnitureTop),
                               ("Furniture shade", Theme.Palette.furnitureShade), ("Fabric", Theme.Palette.fabric), ("Metal", Theme.Palette.metal),
                               ("Hull", Theme.Palette.hull), ("Hull shade", Theme.Palette.hullShade), ("Leaf", Theme.Palette.leaf),
                               ("Water", Theme.Palette.water), ("Gold", Theme.Palette.gold), ("App background", Theme.Palette.background)] {
            swatches.append(Swatch(group: "Room materials", name: name, hex: hex(colour)))
        }
        swatches.append(Swatch(group: "Clothing key colour (the app recolours this)", name: "Cloth", hex: hex(Theme.Clothing.swatches["blue"]!)))
        swatches.append(Swatch(group: "Clothing key colour (the app recolours this)", name: "Mannequin", hex: hex(Theme.Clothing.mannequin)))
        for key in Theme.Clothing.swatches.keys.sorted() {
            swatches.append(Swatch(group: "Clothing colours", name: key, hex: hex(Theme.Clothing.swatches[key]!)))
        }
        struct Manifest: Codable { var made: String; var sections: [ArtSection]; var swatches: [Swatch] }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let manifest = Manifest(made: ISO8601DateFormatter().string(from: .now), sections: sections, swatches: swatches)
        try encoder.encode(manifest).write(to: dir.appendingPathComponent("manifest.json"))
    }
}
