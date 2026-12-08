import SwiftUI
import UIKit

/// A plain mannequin (no face or hair) wearing an outfit, drawn flat. Each piece is drawn from its kind, its colours
/// and its look (sleeves, neckline, fit, length, pattern, exact colour). No images and no AI: it draws from cache.
struct OutfitFigure: View {
    let pieces: [WardrobeItem]
    var defaults: [String: [String: [String: String]]]?

    /// Width over height.
    static let aspect: CGFloat = 1 / FigurePainter.height

    var body: some View {
        Canvas { context, size in
            let side = min(size.width, size.height * Self.aspect)
            var c = context
            c.translateBy(x: (size.width - side) / 2, y: (size.height - side / Self.aspect) / 2)
            FigurePainter(c: c, s: side, outfit: FigureOutfit(pieces, defaults: defaults)).paint()
        }
        .aspectRatio(Self.aspect, contentMode: .fit)
        .accessibilityElement()
        .accessibilityLabel(pieces.isEmpty ? "Mannequin" : "Mannequin wearing " + pieces.map(\.name).joined(separator: ", "))
    }
}

// MARK: What to draw

/// One piece, ready to draw.
struct Garment: Hashable {
    static let usual = ["sleeves": "long", "neck": "crew", "fit": "regular", "length": "regular", "pattern": "plain"]

    var layer: String
    var kind: String
    var look: [String: String]
    var main: Color
    var accent: Color?

    init(_ item: WardrobeItem, defaults: [String: [String: [String: String]]]? = nil) {
        layer = item.layer
        kind = item.category
        let usual = defaults?[item.layer]?[item.category] ?? Self.usual
        look = usual.merging(item.look ?? [:]) { _, own in own }
        let plain = item.colours.filter { $0 != "pattern" }
        if let shade = look["shade"], shade.hasPrefix("#") {
            main = Color(hex: shade, fallback: Theme.Palette.metal)
        } else {
            main = plain.first.flatMap { Theme.Clothing.swatches[$0] } ?? Theme.Palette.metal
        }
        accent = plain.dropFirst().first.flatMap { Theme.Clothing.swatches[$0] }
        if item.colours.contains("pattern"), look["pattern"] == "plain" { look["pattern"] = "print" }
    }

    func value(_ key: String) -> String { look[key] ?? Self.usual[key] ?? "" }

    /// Extra width for the fit, in figure units.
    var fit: CGFloat {
        switch value("fit") { case "slim": -0.015; case "loose": 0.025; default: 0 }
    }
}

/// The outfit sorted into layers. The first piece for each slot wins; accessories aren't drawn.
struct FigureOutfit {
    var top: Garment?
    var bottom: Garment?
    var onePiece: Garment?
    var outer: Garment?
    var shoes: Garment?

    init(_ pieces: [WardrobeItem], defaults: [String: [String: [String: String]]]? = nil) {
        for item in pieces {
            let garment = Garment(item, defaults: defaults)
            switch item.layer {
            case "top": top = top ?? garment
            case "bottom": bottom = bottom ?? garment
            case "one_piece": onePiece = onePiece ?? garment
            case "outer": outer = outer ?? garment
            case "shoes": shoes = shoes ?? garment
            default: break
            }
        }
    }
}

// MARK: The drawing

/// Draws in figure units: 1 wide, `height` tall, scaled by `s`. Back to front: head, body, shoes, bottoms, top, outer.
struct FigurePainter {
    static let height: CGFloat = 2.2

    let c: GraphicsContext
    let s: CGFloat
    let outfit: FigureOutfit
    /// Draw the mannequin itself. Off only when exporting the clothes one piece at a time (`docs/art-assets.md`).
    var mannequin = true

    private typealias A = Theme.Avatar
    private var skin: Color { Theme.Clothing.mannequin }

    func paint() {
        if mannequin {
            head()
            body()
        }
        if let shoes = outfit.shoes { drawShoes(shoes) } else if mannequin { bareFeet() }
        let piece = outfit.onePiece
        if mannequin, outfit.top == nil, piece == nil || piece?.kind == "overalls" { baseTop() }
        if mannequin, outfit.bottom == nil, piece == nil { baseShorts() }
        if let bottom = outfit.bottom { drawBottom(bottom) }
        if let top = outfit.top { drawTop(top) }
        if let piece { drawOnePiece(piece) }
        if let outer = outfit.outer { drawOuter(outer) }
        if mannequin { hands() }
    }

    // MARK: Helpers

    private func P(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x * s, y: y * s) }
    private func R(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> CGRect { CGRect(x: x * s, y: y * s, width: w * s, height: h * s) }

    private func poly(_ points: [(CGFloat, CGFloat)]) -> Path {
        var path = Path()
        guard let first = points.first else { return path }
        path.move(to: P(first.0, first.1))
        for point in points.dropFirst() { path.addLine(to: P(point.0, point.1)) }
        path.closeSubpath()
        return path
    }

    /// The same points on the other side of the body.
    private func mirror(_ points: [(CGFloat, CGFloat)]) -> [(CGFloat, CGFloat)] { points.map { (1 - $0.0, $0.1) } }

    private func fill(_ path: Path, _ colour: Color) { c.fill(path, with: .color(colour)) }

    private func edge(_ path: Path, _ width: CGFloat = 0.006) {
        c.stroke(path, with: .color(A.shade.opacity(0.35)), style: StrokeStyle(lineWidth: width * s, lineCap: .round, lineJoin: .round))
    }

    private func line(_ from: (CGFloat, CGFloat), _ to: (CGFloat, CGFloat), _ colour: Color, _ width: CGFloat = 0.008) {
        var path = Path()
        path.move(to: P(from.0, from.1))
        path.addLine(to: P(to.0, to.1))
        c.stroke(path, with: .color(colour), style: StrokeStyle(lineWidth: width * s, lineCap: .round))
    }

    private func within(_ region: Path, _ draw: (GraphicsContext) -> Void) {
        var layer = c
        layer.clip(to: region)
        draw(layer)
    }

    /// Lines and dots that show up on light and dark cloth alike.
    private func contrast(_ colour: Color) -> Color {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        UIColor(colour).getRed(&r, green: &g, blue: &b, alpha: &a)
        return 0.299 * r + 0.587 * g + 0.114 * b > 0.6 ? A.shade.opacity(0.28) : A.eyeWhite.opacity(0.35)
    }

    /// Fill a piece of cloth: its colour, a soft shadow on one side, its pattern and an outline.
    private func cloth(_ path: Path, _ garment: Garment, colour: Color? = nil) {
        let base = colour ?? garment.main
        fill(path, base)
        within(path) { layer in
            let ink = garment.accent ?? contrast(base)
            switch garment.value("pattern") {
            case "stripes":
                for y in stride(from: 0.40, through: Self.height, by: 0.05) {
                    layer.fill(Path(R(0, y, 1, 0.016)), with: .color(ink))
                }
            case "check":
                for y in stride(from: 0.40, through: Self.height, by: 0.06) { layer.fill(Path(R(0, y, 1, 0.01)), with: .color(ink.opacity(0.8))) }
                for x in stride(from: 0.0, through: 1.0, by: 0.06) { layer.fill(Path(R(x, 0, 0.01, Self.height)), with: .color(ink.opacity(0.8))) }
            case "print":
                for (row, y) in stride(from: 0.42, through: Self.height, by: 0.05).enumerated() {
                    for x in stride(from: row.isMultiple(of: 2) ? 0.0 : 0.025, through: 1.0, by: 0.05) {
                        layer.fill(Ellipse().path(in: R(x, y, 0.014, 0.014)), with: .color(ink))
                    }
                }
            default: break
            }
            layer.fill(Path(R(0.5, 0, 0.5, Self.height)), with: .color(A.shade.opacity(0.10)))
        }
        edge(path)
    }

    // MARK: Head and body

    /// A smooth egg-shaped head on a neck: a dressmaker's mannequin, no face or hair.
    private func head() {
        let neck = poly([(0.455, 0.33), (0.545, 0.33), (0.555, 0.50), (0.445, 0.50)])
        fill(neck, skin)
        fill(poly([(0.50, 0.33), (0.545, 0.33), (0.555, 0.50), (0.50, 0.50)]), A.shade.opacity(0.08))
        let skull = Ellipse().path(in: R(0.385, 0.07, 0.23, 0.30))
        fill(skull, skin)
        within(skull) { layer in
            layer.fill(Path(R(0.5, 0, 0.5, 0.5)), with: .color(A.shade.opacity(0.08)))
            layer.fill(Ellipse().path(in: R(0.42, 0.10, 0.07, 0.10)), with: .color(Theme.Clothing.mannequinShine))
        }
        edge(skull)
    }

    private static let arm: [(CGFloat, CGFloat)] = [(0.235, 0.515), (0.145, 1.07), (0.215, 1.085), (0.305, 0.66)]
    private static let leg: [(CGFloat, CGFloat)] = [(0.30, 1.06), (0.50, 1.06), (0.50, 1.24), (0.47, 1.94), (0.335, 1.94), (0.30, 1.30)]

    private func body() {
        var torso = Path()
        torso.move(to: P(0.44, 0.47))
        torso.addLine(to: P(0.56, 0.47))
        torso.addQuadCurve(to: P(0.77, 0.53), control: P(0.74, 0.49))
        torso.addLine(to: P(0.695, 0.66))  // under the arm, so there's a gap between arm and body
        torso.addLine(to: P(0.69, 1.0))
        torso.addLine(to: P(0.70, 1.10))
        torso.addLine(to: P(0.30, 1.10))
        torso.addLine(to: P(0.31, 1.0))
        torso.addLine(to: P(0.305, 0.66))
        torso.addLine(to: P(0.23, 0.53))
        torso.addQuadCurve(to: P(0.44, 0.47), control: P(0.26, 0.49))
        for part in [torso, poly(Self.arm), poly(mirror(Self.arm)), poly(Self.leg), poly(mirror(Self.leg))] {
            fill(part, skin)
        }
        fill(poly(mirror(Self.arm)), A.shade.opacity(0.08))
        fill(poly(mirror(Self.leg)), A.shade.opacity(0.08))
    }

    private func hands() {
        for x in [0.137, 0.777] as [CGFloat] {
            fill(Ellipse().path(in: R(x, 1.08, 0.086, 0.09)), skin)
        }
    }

    private func bareFeet() {
        for x in [0.31, 0.52] as [CGFloat] { fill(Ellipse().path(in: R(x, 1.91, 0.17, 0.08)), skin) }
    }

    /// A plain grey base layer so the figure is never bare where a piece is missing.
    private var baseColour: Color { A.colour(A.cloth, "grey").opacity(0.55) }

    private func baseTop() {
        var vest = Path()
        vest.move(to: P(0.40, 0.49))
        vest.addQuadCurve(to: P(0.60, 0.49), control: P(0.5, 0.58))
        vest.addLine(to: P(0.64, 0.49))
        vest.addQuadCurve(to: P(0.70, 0.68), control: P(0.63, 0.62))
        vest.addLine(to: P(0.70, 1.08))
        vest.addLine(to: P(0.30, 1.08))
        vest.addLine(to: P(0.30, 0.68))
        vest.addQuadCurve(to: P(0.36, 0.49), control: P(0.37, 0.62))
        vest.closeSubpath()
        fill(vest, baseColour)
    }

    private func baseShorts() {
        let shorts = poly([(0.30, 1.0), (0.70, 1.0), (0.705, 1.26), (0.52, 1.28), (0.5, 1.2), (0.48, 1.28), (0.295, 1.26)])
        fill(shorts, baseColour)
    }

    // MARK: Shoes

    private func drawShoes(_ shoes: Garment) {
        let sole: Color = switch shoes.kind {
        case "sneakers", "runners": shoes.accent ?? A.eyeWhite
        case "boots", "dress_shoes": A.ink
        default: shoes.accent ?? A.ink.opacity(0.7)
        }
        for x in [0.305, 0.515] as [CGFloat] {
            if shoes.kind == "sandals" {
                fill(Ellipse().path(in: R(x + 0.005, 1.91, 0.17, 0.08)), skin)
                fill(RoundedRectangle(cornerRadius: 0.02 * s).path(in: R(x, 2.0, 0.18, 0.025)), sole)
                for y in [1.925, 1.955] as [CGFloat] {
                    fill(Capsule().path(in: R(x + 0.02, y, 0.14, 0.022)), shoes.main)
                }
                continue
            }
            if shoes.kind == "boots" {
                let shaft = Path(roundedRect: R(x + 0.025, 1.80, 0.135, 0.16), cornerRadius: 0.02 * s)
                cloth(shaft, shoes)
            }
            let upper = Path(roundedRect: R(x, 1.915, 0.18, 0.10), cornerRadius: (shoes.kind == "dress_shoes" ? 0.05 : 0.04) * s)
            cloth(upper, shoes)
            within(upper) { layer in layer.fill(Path(R(x, 1.99, 0.18, 0.03)), with: .color(sole)) }
            edge(upper)
            switch shoes.kind {
            case "sneakers", "runners", "other":
                for step in 0..<3 {
                    let y = 1.93 + CGFloat(step) * 0.018
                    line((x + 0.06, y), (x + 0.12, y), contrast(shoes.main), 0.006)
                }
                if shoes.kind == "runners" {
                    var swoosh = Path()
                    swoosh.move(to: P(x + 0.02, 1.975))
                    swoosh.addQuadCurve(to: P(x + 0.16, 1.95), control: P(x + 0.09, 1.995))
                    c.stroke(swoosh, with: .color(shoes.accent ?? contrast(shoes.main)), style: StrokeStyle(lineWidth: 0.01 * s, lineCap: .round))
                }
            case "dress_shoes":
                fill(Ellipse().path(in: R(x + 0.04, 1.935, 0.06, 0.02)), A.eyeWhite.opacity(0.35))
            default: break
            }
        }
    }

    // MARK: Bottoms

    private func legsPath(_ garment: Garment, top: CGFloat = 0.99) -> (path: Path, hem: CGFloat) {
        let fit = garment.fit
        let short = garment.value("length") == "short"
        let hem: CGFloat = short ? 1.42 : 1.935
        // A touch wider than the legs underneath, so no skin shows along the edges.
        let outer: CGFloat = (short ? 0.30 : 0.329) - fit * (garment.value("fit") == "loose" ? 1.2 : 1)
        let inner: CGFloat = short ? 0.488 : 0.474
        let path = poly([(0.305 - fit * 0.5, top), (0.295 - fit, 1.10), (outer, hem), (inner, hem), (0.5, 1.25),
                         (1 - inner, hem), (1 - outer, hem), (0.705 + fit, 1.10), (0.695 + fit * 0.5, top)])
        return (path, hem)
    }

    private func drawBottom(_ garment: Garment) {
        let (path, hem) = legsPath(garment)
        cloth(path, garment)
        let seam = A.shade.opacity(0.3)
        line((0.305, 1.035), (0.695, 1.035), seam, 0.006)
        line((0.5, 1.04), (0.5, 1.17), seam, 0.005)
        switch garment.kind {
        case "jeans":
            let stitch = A.trim.opacity(0.7)
            var pockets = Path()
            pockets.move(to: P(0.32, 1.05)); pockets.addQuadCurve(to: P(0.40, 1.04), control: P(0.37, 1.12))
            pockets.move(to: P(0.68, 1.05)); pockets.addQuadCurve(to: P(0.60, 1.04), control: P(0.63, 1.12))
            c.stroke(pockets, with: .color(stitch), style: StrokeStyle(lineWidth: 0.005 * s, lineCap: .round, dash: [0.01 * s, 0.008 * s]))
        case "trackpants":
            for x in [(0.335, 0.47), (0.53, 0.665)] as [(CGFloat, CGFloat)] where hem > 1.5 {
                fill(Path(roundedRect: R(x.0 - 0.005, hem - 0.04, x.1 - x.0 + 0.01, 0.04), cornerRadius: 0.01 * s), A.shade.opacity(0.25))
            }
            line((0.48, 1.04), (0.47, 1.10), contrast(garment.main), 0.005)
            line((0.52, 1.04), (0.53, 1.10), contrast(garment.main), 0.005)
        case "chinos", "trousers":
            line((0.40, 1.15), (0.40, hem - 0.02), A.shade.opacity(0.18), 0.004)
            line((0.60, 1.15), (0.60, hem - 0.02), A.shade.opacity(0.18), 0.004)
        default: break
        }
    }

    // MARK: Tops

    /// The body of a top or outer layer, from the neck to the hem, without sleeves.
    private func torsoPath(_ garment: Garment, extra: CGFloat, hem: CGFloat, sleeveless: Bool) -> Path {
        let fit = garment.fit + extra
        let hemOut = hem > 1.2 ? 0.27 - fit : 0.30 - fit
        var path = Path()
        if sleeveless {
            path.move(to: P(0.42, 0.475))
            path.addLine(to: P(0.58, 0.475))
            path.addLine(to: P(0.64, 0.48))
            path.addQuadCurve(to: P(0.70 + fit, 0.68), control: P(0.63, 0.62))
            path.addLine(to: P(1 - hemOut, hem))
            path.addLine(to: P(hemOut, hem))
            path.addLine(to: P(0.30 - fit, 0.68))
            path.addQuadCurve(to: P(0.36, 0.48), control: P(0.37, 0.62))
        } else {
            path.move(to: P(0.42, 0.475))
            path.addLine(to: P(0.58, 0.475))
            path.addQuadCurve(to: P(0.77 + fit, 0.53), control: P(0.74 + fit, 0.49))
            path.addLine(to: P(0.70 + fit, 0.66))
            path.addLine(to: P(1 - hemOut, hem))
            path.addLine(to: P(hemOut, hem))
            path.addLine(to: P(0.30 - fit, 0.66))
            path.addLine(to: P(0.23 - fit, 0.53))
            path.addQuadCurve(to: P(0.42, 0.475), control: P(0.26 - fit, 0.49))
        }
        path.closeSubpath()
        return path
    }

    private func sleeves(_ garment: Garment, extra: CGFloat) {
        let fit = garment.fit + extra
        let length = garment.value("sleeves")
        guard length != "none" else { return }
        let left: [(CGFloat, CGFloat)] = length == "short"
            ? [(0.23 - fit, 0.515), (0.185 - fit, 0.77), (0.287 + fit * 0.2, 0.785), (0.31, 0.66)]
            : [(0.23 - fit, 0.515), (0.137 - fit, 1.075), (0.224 + fit * 0.2, 1.088), (0.31, 0.66)]
        for side in [left, mirror(left)] {
            cloth(poly(side), garment)
        }
        if length == "long" {
            line((0.142 - fit, 1.055), (0.222, 1.068), A.shade.opacity(0.3), 0.012)
            line((0.858 + fit, 1.055), (0.778, 1.068), A.shade.opacity(0.3), 0.012)
        }
    }

    /// The opening at the neck, cut out so whatever is underneath (skin, or the top under a jacket) shows.
    private func neckOpening(_ neck: String, outer: Bool) -> Path? {
        switch neck {
        case "v": return poly([(0.43, 0.47), (0.57, 0.47), (0.5, outer ? 0.64 : 0.60)])
        case "lapel": return poly([(0.43, 0.47), (0.57, 0.47), (0.5, 0.70)])
        case "collar" where outer: return poly([(0.42, 0.47), (0.58, 0.47), (0.5, 0.64)])
        case "hood" where outer: return poly([(0.43, 0.47), (0.57, 0.47), (0.5, 0.60)])
        case "turtle": return nil
        default:
            var path = Path()
            path.move(to: P(0.435, 0.47))
            path.addQuadCurve(to: P(0.565, 0.47), control: P(0.5, 0.56))
            path.closeSubpath()
            return path
        }
    }

    /// Collars, hoods, lapels and roll necks, drawn over the cloth.
    private func neckDetail(_ garment: Garment, outer: Bool, hem: CGFloat) {
        let neck = garment.value("neck")
        switch neck {
        case "collar":
            let flap: [(CGFloat, CGFloat)] = outer
                ? [(0.415, 0.465), (0.50, 0.64), (0.44, 0.62), (0.385, 0.50)]
                : [(0.43, 0.465), (0.50, 0.535), (0.455, 0.57), (0.415, 0.50)]
            for side in [flap, mirror(flap)] {
                let path = poly(side)
                fill(path, garment.accent ?? garment.main)
                fill(path, A.eyeWhite.opacity(0.10))
                edge(path)
            }
            if !outer, garment.kind == "shirt" || garment.kind == "polo" {
                let end: CGFloat = garment.kind == "polo" ? 0.66 : hem - 0.03
                line((0.5, 0.54), (0.5, end), A.shade.opacity(0.25), 0.005)
                for y in stride(from: 0.58, through: end, by: 0.08) {
                    fill(Circle().path(in: R(0.493, y, 0.014, 0.014)), contrast(garment.main))
                }
            }
        case "hood":
            for x in [0.455, 0.545] as [CGFloat] where !outer {
                line((x, 0.53), (x, 0.64), contrast(garment.main), 0.006)
            }
        case "turtle":
            let roll = Path(roundedRect: R(0.435, 0.405, 0.13, 0.085), cornerRadius: 0.025 * s)
            cloth(roll, garment)
        case "lapel":
            let lapel: [(CGFloat, CGFloat)] = [(0.43, 0.47), (0.5, 0.70), (0.455, 0.63), (0.425, 0.585), (0.39, 0.52)]
            for side in [lapel, mirror(lapel)] {
                let path = poly(side)
                fill(path, garment.main)
                fill(path, A.shade.opacity(0.18))
                edge(path)
            }
        default: break
        }
    }

    /// A hood lying behind the neck, drawn before the cloth so the neckline sits on top of it.
    private func hoodBehind(_ garment: Garment) {
        guard garment.value("neck") == "hood" else { return }
        let hood = Ellipse().path(in: R(0.34, 0.425, 0.32, 0.12))
        fill(hood, garment.main)
        fill(hood, A.shade.opacity(0.25))
        edge(hood)
    }

    private func drawTop(_ garment: Garment, colourHem: CGFloat? = nil) {
        let usualHem: CGFloat = switch garment.value("length") { case "short": 0.94; case "long": 1.20; default: 1.10 }
        let hem = colourHem ?? usualHem
        hoodBehind(garment)
        sleeves(garment, extra: 0)
        var body = torsoPath(garment, extra: 0, hem: hem, sleeveless: garment.value("sleeves") == "none")
        if let opening = neckOpening(garment.value("neck"), outer: false) { body = body.subtracting(opening) }
        cloth(body, garment)
        neckDetail(garment, outer: false, hem: hem)
    }

    // MARK: One-pieces and outer layers

    private func drawOnePiece(_ garment: Garment) {
        if garment.kind == "overalls" {
            cloth(legsPath(garment, top: 0.99).path, garment)
            let bib = poly([(0.37, 0.64), (0.63, 0.64), (0.645, 1.04), (0.355, 1.04)])
            cloth(bib, garment)
            line((0.385, 0.645), (0.33, 0.505), garment.main, 0.03)
            line((0.615, 0.645), (0.67, 0.505), garment.main, 0.03)
            for x in [0.375, 0.605] as [CGFloat] { fill(Circle().path(in: R(x, 0.65, 0.02, 0.02)), A.trim) }
            return
        }
        drawBottom(garment)
        drawTop(garment, colourHem: 1.10)
        if garment.kind == "jumpsuit" { line((0.31, 1.0), (0.69, 1.0), A.shade.opacity(0.35), 0.016) }
    }

    private func drawOuter(_ garment: Garment) {
        let hem: CGFloat = switch garment.value("length") { case "short": 1.0; case "long": 1.52; default: 1.17 }
        let extra: CGFloat = 0.022
        hoodBehind(garment)
        sleeves(garment, extra: extra)
        var body = torsoPath(garment, extra: extra, hem: hem, sleeveless: garment.value("sleeves") == "none")
        let opening = neckOpening(garment.value("neck"), outer: true)
        if let opening { body = body.subtracting(opening) }
        cloth(body, garment)
        // The front: buttons on a blazer or coat, a zip on the rest.
        let top: CGFloat = opening == nil ? 0.49 : (garment.value("neck") == "lapel" ? 0.70 : 0.62)
        if ["blazer", "coat", "suit"].contains(garment.kind) || garment.value("neck") == "lapel" {
            for y in stride(from: top + 0.04, through: min(hem - 0.06, top + 0.40), by: 0.12) {
                fill(Circle().path(in: R(0.49, y, 0.02, 0.02)), contrast(garment.main))
            }
        } else {
            line((0.5, top), (0.5, hem - 0.01), A.shade.opacity(0.35), 0.006)
        }
        if garment.value("sleeves") != "none", hem > 1.0 {
            for x in [(0.33, 0.42), (0.58, 0.67)] as [(CGFloat, CGFloat)] {
                line((x.0, 0.98), (x.1, 0.98), A.shade.opacity(0.28), 0.006)
            }
        }
        neckDetail(garment, outer: true, hem: hem)
    }
}
