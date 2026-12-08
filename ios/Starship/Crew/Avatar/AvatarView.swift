import SwiftUI

/// A crew member's bust, drawn in layers from their look. No images and no AI.
/// With `backdrop` it sits in a circle (chats, lists); without, it stands free (in their room).
struct AvatarView: View {
    let spec: AvatarSpec            // resolved: every part set
    var expression: AvatarExpression = .neutral
    var backdrop: Color?

    var body: some View {
        Canvas { context, size in
            AvatarPainter(spec: spec, expression: expression, backdrop: backdrop)
                .paint(&context, side: min(size.width, size.height))
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityHidden(true)
    }
}

/// The bust's layers, back to front. The app draws them all; the art export (`docs/art-assets.md`) draws
/// one at a time so each part can be redrawn by hand.
nonisolated enum AvatarLayer: String, CaseIterable, Sendable {
    case backdrop, hairBack, top, neck, ears, head, beard, cheeks, eyes, brows, nose, moustache, mouth, goatee,
         hairFront, eyewear, headwear
}

/// The drawing, in a 1×1 square scaled to the view. Layers go back to front.
struct AvatarPainter {
    let spec: AvatarSpec
    let expression: AvatarExpression
    let backdrop: Color?
    /// Which layers to draw. Everything, except when exporting the art one part at a time.
    var layers: Set<AvatarLayer> = Set(AvatarLayer.allCases)

    private typealias A = Theme.Avatar

    func paint(_ c: inout GraphicsContext, side s: CGFloat) {
        func R(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> CGRect { CGRect(x: x * s, y: y * s, width: w * s, height: h * s) }
        func P(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x * s, y: y * s) }
        func ellipse(_ r: CGRect) -> Path { Ellipse().path(in: r) }
        func star(center: CGPoint, outer: CGFloat, inner: CGFloat) -> Path {
            var path = Path()
            for index in 0..<10 {
                let angle = CGFloat(index) * .pi / 5 - .pi / 2
                let radius = index.isMultiple(of: 2) ? outer : inner
                let point = CGPoint(x: center.x + cos(angle) * radius, y: center.y + sin(angle) * radius)
                if index == 0 { path.move(to: point) } else { path.addLine(to: point) }
            }
            path.closeSubpath()
            return path
        }
        func rounded(_ r: CGRect, _ radius: CGFloat) -> Path { RoundedRectangle(cornerRadius: radius * s, style: .continuous).path(in: r) }
        func fill(_ path: Path, _ colour: Color) { c.fill(path, with: .color(colour)) }
        func stroke(_ path: Path, _ colour: Color, _ width: CGFloat) {
            c.stroke(path, with: .color(colour), style: StrokeStyle(lineWidth: width * s, lineCap: .round, lineJoin: .round))
        }
        /// Fill only the part of `path` that lies inside `region`.
        func fill(_ path: Path, _ colour: Color, within region: CGRect) {
            c.drawLayer { layer in
                layer.clip(to: Path(region))
                layer.fill(path, with: .color(colour))
            }
        }

        let skin = A.colour(A.skins, spec.skin)
        let hairColour = A.colour(A.hair, spec.hairColor)
        let cloth = A.colour(A.cloth, spec.collarColor)
        let hair = spec.hair ?? "none"

        // Head shape, then everything measured from it.
        let head: CGRect = switch spec.face {
        case "round": R(0.29, 0.23, 0.42, 0.43)
        case "square": R(0.30, 0.21, 0.40, 0.45)
        case "long": R(0.32, 0.17, 0.36, 0.51)
        default: R(0.31, 0.20, 0.38, 0.47)
        }
        let hx = head.minX / s, hy = head.minY / s, hw = head.width / s, hh = head.height / s
        let headPath = spec.face == "square" ? rounded(head, 0.12) : ellipse(head)
        let eyeY = hy + hh * 0.50
        let eyeDX = hw * 0.22
        let chinY = hy + hh
        let mouthY = min(eyeY + 0.155, chinY - 0.07)

        // Backdrop
        if let backdrop {
            if layers.contains(.backdrop) { fill(Circle().path(in: R(0, 0, 1, 1)), backdrop) }
            c.clip(to: Circle().path(in: R(0, 0, 1, 1)))
        }

        // Hair behind the head
        if layers.contains(.hairBack) {
        switch hair {
        case "afro": fill(Circle().path(in: R(0.5 - 0.33, hy - 0.10, 0.66, 0.62)), hairColour)
        case "long": fill(rounded(R(hx - 0.05, hy - 0.02, hw + 0.10, 0.84 - hy), 0.15), hairColour)
        case "bob": fill(rounded(R(hx - 0.05, hy - 0.02, hw + 0.10, hh * 0.80), 0.14), hairColour)
        default: break
        }
        }

        // Hood behind the shoulders
        if layers.contains(.top), spec.collar == "hoodie" {
            fill(ellipse(R(0.24, 0.70, 0.52, 0.20)), cloth)
            fill(ellipse(R(0.24, 0.70, 0.52, 0.20)), A.shade.opacity(0.22))
        }

        // Neck, then shoulders
        let neck = R(0.43, chinY - 0.06, 0.14, 0.84 - (chinY - 0.06))
        if layers.contains(.neck) {
            fill(Path(neck), skin)
            fill(Path(neck), A.shade.opacity(0.12))
        }
        if layers.contains(.top) {
        var shoulders = Path()
        shoulders.move(to: P(0.04, 1.02))
        shoulders.addQuadCurve(to: P(0.30, 0.80), control: P(0.06, 0.82))
        shoulders.addLine(to: P(0.70, 0.80))
        shoulders.addQuadCurve(to: P(0.96, 1.02), control: P(0.94, 0.82))
        shoulders.closeSubpath()
        fill(shoulders, cloth)

        // Collar
        func neckOpening(_ radius: CGFloat) {
            var opening = Path()
            opening.move(to: P(0.5 - radius, 0.80))
            opening.addQuadCurve(to: P(0.5 + radius, 0.80), control: P(0.5, 0.80 + radius * 1.6))
            opening.closeSubpath()
            fill(opening, skin)
            fill(opening, A.shade.opacity(0.12))
            var rim = Path()
            rim.move(to: P(0.5 - radius, 0.80))
            rim.addQuadCurve(to: P(0.5 + radius, 0.80), control: P(0.5, 0.80 + radius * 1.6))
            stroke(rim, A.shade.opacity(0.25), 0.012)
        }
        switch spec.collar {
        case "vneck":
            var v = Path()
            v.move(to: P(0.42, 0.80)); v.addLine(to: P(0.58, 0.80)); v.addLine(to: P(0.5, 0.92)); v.closeSubpath()
            fill(v, skin)
            fill(v, A.shade.opacity(0.12))
            var rim = Path()
            rim.move(to: P(0.42, 0.80)); rim.addLine(to: P(0.5, 0.92)); rim.addLine(to: P(0.58, 0.80))
            stroke(rim, A.shade.opacity(0.25), 0.012)
        case "uniform":
            neckOpening(0.06)
            var band = Path()
            band.move(to: P(0.30, 0.805)); band.addLine(to: P(0.70, 0.805))
            stroke(band, A.trim, 0.018)
            fill(Circle().path(in: R(0.64, 0.86, 0.06, 0.06)), A.trim)
        case "hoodie":
            neckOpening(0.07)
            for x in [0.46, 0.54] as [CGFloat] {
                var string = Path()
                string.move(to: P(x, 0.83)); string.addLine(to: P(x, 0.93))
                stroke(string, A.eyeWhite.opacity(0.75), 0.010)
            }
        case "turtleneck":
            let roll = rounded(R(0.41, chinY + 0.02, 0.18, 0.82 - chinY), 0.03)
            fill(roll, cloth)
            fill(roll, A.shade.opacity(0.14))
        case "jacket":  // a trophy look: lapels and a zip
            neckOpening(0.075)
            for side in [-1.0, 1.0] as [CGFloat] {
                var lapel = Path()
                lapel.move(to: P(0.5 + side * 0.075, 0.80))
                lapel.addLine(to: P(0.5 + side * 0.20, 0.81))
                lapel.addLine(to: P(0.5 + side * 0.03, 1.0))
                lapel.closeSubpath()
                fill(lapel, A.shade.opacity(0.28))
            }
            var zip = Path()
            zip.move(to: P(0.5, 0.86)); zip.addLine(to: P(0.5, 1.0))
            stroke(zip, A.trim, 0.012)
            fill(rounded(R(0.30, 0.88, 0.07, 0.035), 0.01), A.trim)
        default:
            neckOpening(0.075)
        }
        }

        // Ears and head
        if layers.contains(.ears) {
            for x in [hx - 0.035, hx + hw - 0.025] {
                let ear = ellipse(R(x, eyeY - 0.045, 0.06, 0.10))
                fill(ear, skin)
                fill(ear, A.shade.opacity(0.10))
            }
        }
        if layers.contains(.head) { fill(headPath, skin) }

        // Stubble and beard sit on the jaw
        let jaw = R(0, eyeY + 0.075, 1, 1)
        if layers.contains(.beard) {
        switch spec.facialHair {
        case "stubble":
            fill(headPath, hairColour.opacity(0.28), within: jaw)
        case "beard":
            fill(headPath, hairColour, within: jaw)
            fill(ellipse(R(0.5 - hw * 0.25, chinY - 0.08, hw * 0.5, 0.12)), hairColour)
            fill(ellipse(R(0.5 - 0.065, mouthY - 0.03, 0.13, 0.06)), skin)
        default: break
        }
        }

        // Cheeks
        if layers.contains(.cheeks), expression == .happy, spec.facialHair != "beard" {
            for side in [-1.0, 1.0] as [CGFloat] {
                fill(ellipse(R(0.5 + side * eyeDX - 0.03, eyeY + 0.06, 0.06, 0.03)), A.blush.opacity(0.35))
            }
        }

        // Eyes
        let e: CGFloat = 0.042 * (expression == .surprised ? 1.2 : 1)
        for side in [-1.0, 1.0] as [CGFloat] where layers.contains(.eyes) {
            let x = 0.5 + side * eyeDX
            let white: CGRect = switch spec.eyes {
            case "almond": R(x - e * 1.3, eyeY - e * 0.75, e * 2.6, e * 1.5)
            case "sleepy": R(x - e * 1.1, eyeY - e * 0.8, e * 2.2, e * 1.6)
            case "wide": R(x - e * 1.15, eyeY - e * 1.15, e * 2.3, e * 2.3)
            default: R(x - e * 0.95, eyeY - e * 0.95, e * 1.9, e * 1.9)
            }
            fill(ellipse(white), A.eyeWhite)
            let pupil = e * 0.58
            fill(Circle().path(in: R(x - pupil, eyeY - pupil, pupil * 2, pupil * 2)), A.ink)
            fill(Circle().path(in: R(x - pupil * 0.55, eyeY - pupil * 0.7, pupil * 0.5, pupil * 0.5)), A.eyeWhite.opacity(0.9))
            if spec.eyes == "sleepy" {
                fill(Path(white), skin, within: R(0, 0, 1, eyeY))
                var lid = Path()
                lid.move(to: P(x - e * 1.1, eyeY)); lid.addLine(to: P(x + e * 1.1, eyeY))
                stroke(lid, A.ink, 0.009)
            }
            if expression == .happy {  // a smiling lower lid, kept to the eye so it never paints over a beard
                fill(ellipse(R(x - e * 1.5, eyeY + e * 0.35, e * 3.0, e * 1.8)), skin, within: white)
            }
        }

        // Brows
        let browY = eyeY - (expression == .surprised ? 0.088 : expression == .focused ? 0.058 : 0.068)
        let thickness: CGFloat = switch spec.brows {
        case "thick": 0.030
        case "thin": 0.009
        case "arched": 0.016
        default: 0.019
        }
        for side in [-1.0, 1.0] as [CGFloat] where layers.contains(.brows) {
            let x = 0.5 + side * eyeDX
            let inner = x - side * 0.05, outer = x + side * 0.05
            let innerY = browY + (expression == .focused ? 0.022 : 0)
            var brow = Path()
            brow.move(to: P(inner, innerY))
            if spec.brows == "arched" {
                brow.addQuadCurve(to: P(outer, browY + 0.012), control: P(x, browY - 0.028))
            } else {
                brow.addLine(to: P(outer, browY))
            }
            stroke(brow, hairColour, thickness)
        }

        // Nose
        var nose = Path()
        nose.move(to: P(0.49, eyeY + 0.07))
        nose.addQuadCurve(to: P(0.502, eyeY + 0.105), control: P(0.528, eyeY + 0.10))
        if layers.contains(.nose) { stroke(nose, A.shade.opacity(0.28), 0.012) }

        if layers.contains(.moustache), spec.facialHair == "moustache" {
            fill(rounded(R(0.5 - 0.07, mouthY - 0.045, 0.14, 0.032), 0.016), hairColour)
        }

        // Mouth
        if layers.contains(.mouth) {
        switch expression {
        case .happy:
            var smile = Path()
            smile.move(to: P(0.5 - 0.06, mouthY - 0.008))
            smile.addQuadCurve(to: P(0.5 + 0.06, mouthY - 0.008), control: P(0.5, mouthY + 0.075))
            smile.closeSubpath()
            fill(smile, A.mouth)
        case .focused:
            var line = Path()
            line.move(to: P(0.5 - 0.035, mouthY + 0.004)); line.addLine(to: P(0.5 + 0.035, mouthY + 0.004))
            stroke(line, A.mouth, 0.013)
        case .surprised:
            fill(ellipse(R(0.5 - 0.026, mouthY - 0.012, 0.052, 0.062)), A.mouth)
        case .neutral:
            var line = Path()
            line.move(to: P(0.5 - 0.045, mouthY))
            line.addQuadCurve(to: P(0.5 + 0.045, mouthY), control: P(0.5, mouthY + 0.018))
            stroke(line, A.mouth, 0.013)
        }
        }

        if layers.contains(.goatee), spec.facialHair == "goatee" {
            fill(rounded(R(0.5 - 0.035, mouthY + 0.035, 0.07, max(0.03, min(0.07, chinY - mouthY - 0.02))), 0.02), hairColour)
        }

        // Hair in front: a cap of hair above the hairline, then each style's extras
        if layers.contains(.hairFront), hair != "none" && hair != "mohawk" {
            let hairline = hy + hh * (hair == "buzz" ? 0.16 : hair == "afro" ? 0.22 : 0.24)
            let top = hair == "buzz" ? ellipse(R(hx - 0.006, hy - 0.012, hw + 0.012, hh * 0.7))
                                     : ellipse(R(hx - 0.018, hy - 0.035, hw + 0.036, hh * 0.75))
            fill(top, hair == "buzz" ? hairColour.opacity(0.8) : hairColour, within: R(0, 0, 1, hairline))
            switch hair {
            case "side":
                fill(ellipse(R(hx - 0.01, hy + hh * 0.10, hw * 0.62, hh * 0.24)), hairColour)
            case "short":
                for x in [hx - 0.004, hx + hw - 0.026] {
                    fill(rounded(R(x, hairline - 0.01, 0.03, max(0.02, eyeY - hairline - 0.02)), 0.01), hairColour)
                }
            case "bob", "long":
                let length = hair == "bob" ? hh * 0.62 : hh * 0.86
                fill(rounded(R(hx - 0.04, hairline - 0.03, 0.075, length), 0.035), hairColour)
                fill(rounded(R(hx + hw - 0.035, hairline - 0.03, 0.075, length), 0.035), hairColour)
            case "bun":
                fill(Circle().path(in: R(0.5 - 0.075, hy - 0.115, 0.15, 0.15)), hairColour)
            case "curly":
                for step in 0...8 {
                    let t = CGFloat.pi * (1.06 + 0.88 * CGFloat(step) / 8)
                    let cx = 0.5 + hw * 0.52 * cos(t), cy = hy + hh * 0.34 + hh * 0.40 * sin(t)
                    fill(Circle().path(in: R(cx - 0.05, cy - 0.05, 0.10, 0.10)), hairColour)
                }
            default: break
            }
        }
        if layers.contains(.hairFront), hair == "mohawk" {
            fill(rounded(R(0.5 - 0.04, hy - 0.09, 0.08, hh * 0.36), 0.04), hairColour)
        }

        // Eyewear
        if layers.contains(.eyewear) {
        switch spec.eyewear {
        case "round", "square":
            for side in [-1.0, 1.0] as [CGFloat] {
                let x = 0.5 + side * eyeDX
                let lens = spec.eyewear == "round" ? Circle().path(in: R(x - 0.062, eyeY - 0.062, 0.124, 0.124))
                                                   : rounded(R(x - 0.066, eyeY - 0.046, 0.132, 0.092), 0.022)
                fill(lens, A.eyeWhite.opacity(0.10))
                stroke(lens, A.ink, 0.012)
            }
            var bridge = Path()
            bridge.move(to: P(0.5 - eyeDX + 0.062, eyeY - 0.01)); bridge.addLine(to: P(0.5 + eyeDX - 0.062, eyeY - 0.01))
            stroke(bridge, A.ink, 0.012)
        case "visor":
            let band = rounded(R(hx - 0.012, eyeY - 0.048, hw + 0.024, 0.096), 0.048)
            fill(band, A.visor.opacity(0.78))
            var shine = Path()
            shine.move(to: P(hx + 0.04, eyeY - 0.022)); shine.addLine(to: P(hx + hw * 0.45, eyeY - 0.022))
            stroke(shine, A.eyeWhite.opacity(0.5), 0.012)
        case "monocle":
            let x = 0.5 + eyeDX
            stroke(Circle().path(in: R(x - 0.066, eyeY - 0.066, 0.132, 0.132)), A.trim, 0.013)
            var chain = Path()
            chain.move(to: P(x + 0.02, eyeY + 0.064))
            chain.addQuadCurve(to: P(x + 0.06, eyeY + 0.22), control: P(x + 0.07, eyeY + 0.12))
            stroke(chain, A.trim.opacity(0.8), 0.007)
        case "stars":  // a trophy look
            for side in [-1.0, 1.0] as [CGFloat] {
                let lens = star(center: P(0.5 + side * eyeDX, eyeY), outer: 0.078 * s, inner: 0.036 * s)
                fill(lens, A.trim.opacity(0.85))
                stroke(lens, A.ink, 0.010)
            }
            var bridge = Path()
            bridge.move(to: P(0.5 - eyeDX + 0.05, eyeY - 0.01)); bridge.addLine(to: P(0.5 + eyeDX - 0.05, eyeY - 0.01))
            stroke(bridge, A.ink, 0.012)
        default: break
        }
        }

        // Headwear
        let hat = cloth == A.colour(A.cloth, "white") ? A.colour(A.cloth, "navy") : cloth
        guard layers.contains(.headwear) else { return }
        switch spec.headwear {
        case "cap":
            fill(ellipse(R(hx - 0.03, hy - 0.06, hw + 0.06, hh * 0.8)), hat, within: R(0, 0, 1, hy + hh * 0.28))
            let brim = ellipse(R(0.5 - 0.02, hy + hh * 0.22, hw * 0.78, 0.055))
            fill(brim, hat)
            fill(brim, A.shade.opacity(0.25))
        case "beanie":
            fill(ellipse(R(hx - 0.035, hy - 0.08, hw + 0.07, hh * 0.9)), hat, within: R(0, 0, 1, hy + hh * 0.30))
            let fold = rounded(R(hx - 0.04, hy + hh * 0.22, hw + 0.08, 0.06), 0.03)
            fill(fold, hat)
            fill(fold, A.shade.opacity(0.18))
            fill(Circle().path(in: R(0.5 - 0.032, hy - 0.10, 0.064, 0.064)), hat)
        case "headset":
            var band = Path()
            band.move(to: P(hx - 0.02, eyeY - 0.03))
            band.addQuadCurve(to: P(hx + hw + 0.02, eyeY - 0.03), control: P(0.5, hy - 0.15))
            stroke(band, A.ink, 0.024)
            for x in [hx - 0.055, hx + hw - 0.005] {
                fill(rounded(R(x, eyeY - 0.05, 0.06, 0.11), 0.022), A.ink)
            }
            var mic = Path()
            mic.move(to: P(hx - 0.02, eyeY + 0.05))
            mic.addQuadCurve(to: P(0.5 - 0.075, mouthY + 0.01), control: P(hx, mouthY + 0.03))
            stroke(mic, A.ink, 0.012)
            fill(Circle().path(in: R(0.5 - 0.09, mouthY - 0.005, 0.03, 0.03)), A.trim)
        case "beret":
            let beret = ellipse(R(hx - 0.06, hy - 0.07, hw * 0.98, hh * 0.30))
            fill(beret, hat)
            fill(beret, A.shade.opacity(0.10))
            fill(rounded(R(hx + hw * 0.4, hy - 0.095, 0.02, 0.03), 0.01), hat)
        case "captain":  // trophy looks from here down
            let top = ellipse(R(hx - 0.06, hy - 0.09, hw + 0.12, hh * 0.42))
            fill(top, A.eyeWhite)
            fill(top, A.shade.opacity(0.06))
            let band = rounded(R(hx - 0.02, hy + hh * 0.10, hw + 0.04, 0.07), 0.02)
            fill(band, A.ink)
            let peak = ellipse(R(hx + 0.01, hy + hh * 0.10 + 0.045, hw - 0.02, 0.06))
            fill(peak, A.ink)
            fill(Circle().path(in: R(0.5 - 0.035, hy + hh * 0.10 - 0.02, 0.07, 0.07)), A.trim)
        case "crown":
            var crown = Path()
            let base = hy + 0.02, peak = hy - 0.12, left = hx + 0.02, right = hx + hw - 0.02
            crown.move(to: P(left, base))
            for index in 0...4 {
                let x = left + (right - left) * CGFloat(index) / 4
                crown.addLine(to: P(x, index % 2 == 0 ? peak : peak + 0.07))
            }
            crown.addLine(to: P(right, base))
            crown.closeSubpath()
            fill(crown, A.trim)
            fill(rounded(R(left, base - 0.035, right - left, 0.035), 0.008), A.trim)
            fill(rounded(R(left, base - 0.035, right - left, 0.035), 0.008), A.shade.opacity(0.15))
            for (index, x) in [left, (left + right) / 2, right].enumerated() {
                fill(Circle().path(in: R(x - 0.018, peak - 0.018, 0.036, 0.036)), index == 1 ? A.jewel : A.visor)
            }
        case "helmet":
            let bubble = Circle().path(in: R(0.5 - 0.34, hy - 0.15, 0.68, 0.68))
            fill(bubble, A.visor.opacity(0.14))
            stroke(bubble, A.eyeWhite.opacity(0.55), 0.016)
            fill(rounded(R(0.22, hy + 0.47, 0.56, 0.06), 0.03), A.colour(A.cloth, "silver"))
            var shine = Path()
            shine.addArc(center: P(0.5, hy + 0.19), radius: 0.28 * s, startAngle: .degrees(200), endAngle: .degrees(240), clockwise: false)
            stroke(shine, A.eyeWhite.opacity(0.7), 0.018)
        default: break
        }
    }
}
