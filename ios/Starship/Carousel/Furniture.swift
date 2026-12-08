import SwiftUI

/// Draws simple solid furniture in a room's perspective: boxes with a front, a side and a top face that
/// lean towards the back wall, so a desk reads as a desk and a bed as a bed.
nonisolated struct Sketch {
    let context: GraphicsContext
    let size: CGSize
    let back: CGRect          // the back wall; its centre is where lines vanish
    let accent: Color
    let glow: Double          // 0…1, how bright the room's lighting is

    private var vanish: CGPoint { CGPoint(x: back.midX, y: back.midY) }

    // MARK: Placing things on the floor

    /// t runs 0 at the back wall to 1 at the front edge.
    func floorY(_ t: CGFloat) -> CGFloat { back.maxY + (size.height - back.maxY) * t }
    /// u runs 0 at the left to 1 at the right, at depth t.
    func floorX(_ u: CGFloat, _ t: CGFloat) -> CGFloat {
        let left = back.minX + (0 - back.minX) * t
        let width = back.width + (size.width - back.width) * t
        return left + width * u
    }
    /// How big things are at depth t, as a share of their size at the front.
    func scale(_ t: CGFloat) -> CGFloat { back.width / size.width + (1 - back.width / size.width) * t }

    /// A box standing on the floor at depth t, from u0 to u1 across, `height` tall (as a share of the room's height).
    func box(u0: CGFloat, u1: CGFloat, t: CGFloat, height: CGFloat, lift: CGFloat = 0,
             body: Color = Theme.Palette.furniture, top: Color = Theme.Palette.furnitureTop, depth: CGFloat = 0.12) -> CGRect {
        let bottom = floorY(t) - lift * size.height * scale(t)
        let rect = CGRect(x: floorX(u0, t), y: bottom - height * size.height * scale(t),
                          width: floorX(u1, t) - floorX(u0, t), height: height * size.height * scale(t))
        block(rect, body: body, top: top, depth: depth)
        return rect
    }

    func block(_ rect: CGRect, body: Color, top: Color, depth: CGFloat = 0.12) {
        func toward(_ point: CGPoint) -> CGPoint {
            CGPoint(x: point.x + (vanish.x - point.x) * depth, y: point.y + (vanish.y - point.y) * depth)
        }
        let tl = CGPoint(x: rect.minX, y: rect.minY), tr = CGPoint(x: rect.maxX, y: rect.minY)
        let backLeft = toward(tl), backRight = toward(tr)
        // The side we can see: the one facing the middle of the room
        if rect.maxX < vanish.x {
            fill([tr, backRight, CGPoint(x: backRight.x, y: backRight.y + rect.height * (1 - depth)), CGPoint(x: rect.maxX, y: rect.maxY)],
                 Theme.Palette.furnitureShade)
        } else if rect.minX > vanish.x {
            fill([tl, backLeft, CGPoint(x: backLeft.x, y: backLeft.y + rect.height * (1 - depth)), CGPoint(x: rect.minX, y: rect.maxY)],
                 Theme.Palette.furnitureShade)
        }
        context.fill(Path(rect), with: .color(body))
        fill([tl, tr, backRight, backLeft], top)
        line([tl, tr], Theme.Palette.hullEdge, 1)
    }

    // MARK: Primitives

    func fill(_ points: [CGPoint], _ colour: Color) {
        var path = Path()
        path.addLines(points)
        path.closeSubpath()
        context.fill(path, with: .color(colour))
    }

    func line(_ points: [CGPoint], _ colour: Color, _ width: CGFloat) {
        var path = Path()
        path.addLines(points)
        context.stroke(path, with: .color(colour), style: StrokeStyle(lineWidth: width, lineCap: .round, lineJoin: .round))
    }

    func rounded(_ rect: CGRect, _ radius: CGFloat, _ colour: Color) {
        context.fill(Path(roundedRect: rect, cornerRadius: radius), with: .color(colour))
    }

    func oval(_ rect: CGRect, _ colour: Color) {
        context.fill(Path(ellipseIn: rect), with: .color(colour))
    }

    func ring(_ rect: CGRect, _ colour: Color, _ width: CGFloat) {
        context.stroke(Path(ellipseIn: rect), with: .color(colour), lineWidth: width)
    }

    func shadow(under rect: CGRect) {
        oval(CGRect(x: rect.minX - rect.width * 0.05, y: rect.maxY - rect.height * 0.08 - 3,
                    width: rect.width * 1.1, height: max(6, rect.height * 0.16)), Theme.Palette.roomShadow.opacity(0.35))
    }

    /// A screen: dark glass with a soft wash of the room's colour. The wash is mixed into the glass rather than
    /// laid over it, so it looks the same and also exports cleanly to vector art (`docs/art-assets.md`).
    func screen(_ rect: CGRect) {
        rounded(rect, 3, Theme.Palette.hullShade)
        let glass = Theme.Palette.hullShade
        context.fill(Path(roundedRect: rect.insetBy(dx: 2, dy: 2), cornerRadius: 2), with: .linearGradient(
            Gradient(colors: [glass.mix(with: accent, by: 0.55 * glow, in: .device), glass.mix(with: accent, by: 0.12 * glow, in: .device)]),
            startPoint: CGPoint(x: rect.midX, y: rect.minY), endPoint: CGPoint(x: rect.midX, y: rect.maxY)))
        for row in 1...2 {
            let y = rect.minY + rect.height * CGFloat(row) / 3.4
            line([CGPoint(x: rect.minX + rect.width * 0.18, y: y), CGPoint(x: rect.minX + rect.width * (row == 1 ? 0.7 : 0.5), y: y)],
                 Theme.Palette.textPrimary.opacity(0.35 * glow), 1)
        }
    }

    /// A chair seen from behind: seat, backrest with a stripe of colour, on a single stem.
    func chair(u: CGFloat, t: CGFloat, width: CGFloat) {
        let s = scale(t), w = size.width * width * s, h = size.height
        let x = floorX(u, t), floor = floorY(t)
        let stem = CGRect(x: x - w * 0.06, y: floor - h * 0.06 * s, width: w * 0.12, height: h * 0.06 * s)
        oval(CGRect(x: x - w * 0.4, y: floor - h * 0.012 * s, width: w * 0.8, height: h * 0.024 * s), Theme.Palette.roomShadow.opacity(0.35))
        context.fill(Path(stem), with: .color(Theme.Palette.metal.opacity(0.7)))
        let seat = CGRect(x: x - w / 2, y: stem.minY - h * 0.025 * s, width: w, height: h * 0.025 * s)
        block(seat, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop, depth: 0.14)
        let rest = CGRect(x: x - w * 0.42, y: seat.minY - h * 0.11 * s, width: w * 0.84, height: h * 0.12 * s)
        rounded(rest, w * 0.12, Theme.Palette.fabric)
        rounded(CGRect(x: rest.midX - w * 0.04, y: rest.minY + rest.height * 0.15, width: w * 0.08, height: rest.height * 0.7), w * 0.04,
                accent.opacity(0.85))
    }

    func plant(u: CGFloat, t: CGFloat, height: CGFloat) {
        let pot = box(u0: u - 0.04, u1: u + 0.04, t: t, height: height * 0.35, body: Theme.Palette.furnitureShade, top: Theme.Palette.furniture)
        let s = scale(t), unit = size.height * height * s
        for (dx, dy, tilt) in [(-0.5, 0.75, -0.6), (0.4, 0.85, 0.5), (0.0, 1.05, 0.0), (-0.2, 0.55, -0.3), (0.3, 0.6, 0.4)] {
            var leaf = context
            leaf.translateBy(x: pot.midX + pot.width * dx, y: pot.minY - unit * dy * 0.5)
            leaf.rotate(by: .radians(tilt))
            leaf.fill(Path(ellipseIn: CGRect(x: -unit * 0.09, y: -unit * 0.25, width: unit * 0.18, height: unit * 0.5)),
                      with: .color(Theme.Palette.leaf.opacity(0.85)))
        }
    }
}

/// Each room's furniture.
nonisolated enum Furniture {
    static func draw(_ key: String, in sketch: Sketch) {
        let k = sketch, h = sketch.size.height, w = sketch.size.width, accent = sketch.accent
        switch key {
        case "bridge":
            let console = k.box(u0: 0.14, u1: 0.86, t: 0.1, height: 0.09)
            k.line([CGPoint(x: console.minX + 4, y: console.minY + 3), CGPoint(x: console.maxX - 4, y: console.minY + 3)], accent.opacity(0.9 * k.glow), 2)
            for share in [0.2, 0.62] {
                k.screen(CGRect(x: console.minX + console.width * share, y: console.minY - h * 0.085, width: console.width * 0.2, height: h * 0.07))
            }
            k.chair(u: 0.42, t: 0.62, width: 0.22)

        case "navigation":
            let s = k.scale(0.38), x = k.floorX(0.45, 0.38), floor = k.floorY(0.38)
            let top = CGRect(x: x - w * 0.22 * s, y: floor - h * 0.11 * s, width: w * 0.44 * s, height: h * 0.06 * s)
            k.oval(CGRect(x: x - w * 0.12 * s, y: floor - h * 0.012 * s, width: w * 0.24 * s, height: h * 0.024 * s), Theme.Palette.roomShadow.opacity(0.35))
            k.context.fill(Path(CGRect(x: x - w * 0.05 * s, y: top.midY, width: w * 0.1 * s, height: floor - top.midY)), with: .color(Theme.Palette.furniture))
            k.oval(top.offsetBy(dx: 0, dy: 3), Theme.Palette.furnitureShade)
            k.oval(top, Theme.Palette.furnitureTop)
            k.ring(top.insetBy(dx: 3, dy: 1.5), accent.opacity(0.9 * k.glow), 2)
            // The projection rising off the table
            var beam = Path()
            beam.addLines([CGPoint(x: top.minX + top.width * 0.2, y: top.midY), CGPoint(x: top.maxX - top.width * 0.2, y: top.midY),
                           CGPoint(x: top.maxX, y: top.midY - h * 0.16), CGPoint(x: top.minX, y: top.midY - h * 0.16)])
            beam.closeSubpath()
            k.context.fill(beam, with: .linearGradient(Gradient(colors: [accent.opacity(0.3 * k.glow), accent.opacity(0)]),
                                                       startPoint: CGPoint(x: x, y: top.midY), endPoint: CGPoint(x: x, y: top.midY - h * 0.16)))
            k.ring(CGRect(x: top.minX + top.width * 0.1, y: top.midY - h * 0.1, width: top.width * 0.8, height: top.height * 0.7), accent.opacity(0.7 * k.glow), 1.5)
            k.ring(CGRect(x: top.minX + top.width * 0.25, y: top.midY - h * 0.145, width: top.width * 0.5, height: top.height * 0.45), accent.opacity(0.5 * k.glow), 1.2)
            k.oval(CGRect(x: x - 5, y: top.midY - h * 0.125, width: 10, height: 10), accent.opacity(0.9 * k.glow))
            k.chair(u: 0.2, t: 0.75, width: 0.16)

        case "studio":
            let desk = k.box(u0: 0.08, u1: 0.62, t: 0.08, height: 0.018, lift: 0.085)
            for u in [0.11, 0.59] {
                k.box(u0: u - 0.012, u1: u + 0.012, t: 0.08, height: 0.085, body: Theme.Palette.furnitureShade, top: Theme.Palette.furnitureShade, depth: 0.02)
            }
            k.screen(CGRect(x: desk.minX + desk.width * 0.18, y: desk.minY - h * 0.11, width: desk.width * 0.42, height: h * 0.09))
            k.rounded(CGRect(x: desk.minX + desk.width * 0.37, y: desk.minY - h * 0.02, width: desk.width * 0.04, height: h * 0.02), 1, Theme.Palette.metal)
            k.screen(CGRect(x: desk.minX + desk.width * 0.66, y: desk.minY - h * 0.075, width: desk.width * 0.2, height: h * 0.065))
            let speaker = k.box(u0: 0.8, u1: 0.92, t: 0.04, height: 0.17, body: Theme.Palette.furnitureShade, top: Theme.Palette.furniture)
            for share in [0.3, 0.68] {
                let d = speaker.width * 0.55
                k.ring(CGRect(x: speaker.midX - d / 2, y: speaker.minY + speaker.height * share - d / 2, width: d, height: d), accent.opacity(0.6), 1.5)
            }
            k.chair(u: 0.36, t: 0.55, width: 0.18)

        case "comms":
            let desk = k.box(u0: 0.18, u1: 0.84, t: 0.06, height: 0.08)
            for (index, share) in [0.02, 0.35, 0.68].enumerated() {
                let panel = CGRect(x: desk.minX + desk.width * share, y: desk.minY - h * 0.1 - (index == 1 ? h * 0.02 : 0),
                                   width: desk.width * 0.3, height: h * 0.08)
                k.screen(panel)
            }
            // A dish on a stand
            let s = k.scale(0.55), x = k.floorX(0.16, 0.55), floor = k.floorY(0.55)
            k.line([CGPoint(x: x, y: floor), CGPoint(x: x, y: floor - h * 0.14 * s)], Theme.Palette.metal, 3)
            k.line([CGPoint(x: x - w * 0.05 * s, y: floor), CGPoint(x: x + w * 0.05 * s, y: floor)], Theme.Palette.metal, 3)
            var dish = k.context
            dish.translateBy(x: x, y: floor - h * 0.16 * s)
            dish.rotate(by: .degrees(-28))
            let r = w * 0.1 * s
            var bowl = Path()
            bowl.addArc(center: .zero, radius: r, startAngle: .degrees(0), endAngle: .degrees(180), clockwise: false)
            bowl.closeSubpath()
            dish.fill(bowl, with: .color(Theme.Palette.furnitureTop))
            dish.stroke(Path(CGRect(x: -r, y: -1, width: r * 2, height: 2)), with: .color(accent.opacity(0.8)), lineWidth: 1.5)
            dish.stroke(Path { $0.move(to: .zero); $0.addLine(to: CGPoint(x: 0, y: -r * 0.8)) }, with: .color(Theme.Palette.metal), lineWidth: 2)

        case "shuttle":
            let crate = k.box(u0: 0.04, u1: 0.3, t: 0.06, height: 0.12)
            k.box(u0: 0.08, u1: 0.25, t: 0.06, height: 0.08, lift: 0.12)
            k.line([CGPoint(x: crate.minX + crate.width * 0.15, y: crate.maxY - 4), CGPoint(x: crate.minX + crate.width * 0.4, y: crate.minY + 4)], accent.opacity(0.8), 2)
            k.line([CGPoint(x: crate.minX + crate.width * 0.45, y: crate.maxY - 4), CGPoint(x: crate.minX + crate.width * 0.7, y: crate.minY + 4)], accent.opacity(0.8), 2)
            k.box(u0: 0.06, u1: 0.24, t: 0.36, height: 0.08)
            let case_ = k.box(u0: 0.4, u1: 0.56, t: 0.58, height: 0.1, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop, depth: 0.08)
            k.context.stroke(Path(roundedRect: CGRect(x: case_.midX - case_.width * 0.18, y: case_.minY - case_.height * 0.22,
                                                      width: case_.width * 0.36, height: case_.height * 0.3), cornerRadius: 3),
                             with: .color(Theme.Palette.metal), lineWidth: 2)
            k.context.fill(Path(CGRect(x: case_.minX, y: case_.midY - 2, width: case_.width, height: 4)), with: .color(accent.opacity(0.85)))

        case "vault":
            let back = k.back, radius = back.height * 0.22
            let centre = CGPoint(x: back.minX + back.width * 0.68, y: back.maxY - back.height * 0.25)
            let door = CGRect(x: centre.x - radius, y: centre.y - radius, width: radius * 2, height: radius * 2)
            k.oval(door.insetBy(dx: -4, dy: -4), Theme.Palette.hullShade)
            k.oval(door, Theme.Palette.metal.opacity(0.55))
            k.oval(door.insetBy(dx: radius * 0.16, dy: radius * 0.16), Theme.Palette.furniture)
            k.ring(door.insetBy(dx: radius * 0.16, dy: radius * 0.16), accent.opacity(0.8 * k.glow), 1.5)
            for index in 0..<8 {
                let angle = Double(index) / 8 * 2 * .pi
                let bolt = CGPoint(x: centre.x + cos(angle) * radius * 0.92, y: centre.y + sin(angle) * radius * 0.92)
                k.oval(CGRect(x: bolt.x - 2, y: bolt.y - 2, width: 4, height: 4), Theme.Palette.hullShade)
            }
            k.ring(CGRect(x: centre.x - radius * 0.35, y: centre.y - radius * 0.35, width: radius * 0.7, height: radius * 0.7), Theme.Palette.metal, 2.5)
            for index in 0..<3 {
                let angle = Double(index) / 3 * 2 * .pi + 0.3
                k.line([centre, CGPoint(x: centre.x + cos(angle) * radius * 0.5, y: centre.y + sin(angle) * radius * 0.5)], Theme.Palette.metal, 2.5)
            }
            let counter = k.box(u0: 0.04, u1: 0.42, t: 0.18, height: 0.11)
            k.line([CGPoint(x: counter.minX + 4, y: counter.midY), CGPoint(x: counter.maxX - 4, y: counter.midY)], Theme.Palette.seam, 1)
            for share in [0.25, 0.75] {
                k.line([CGPoint(x: counter.minX + counter.width * share - 6, y: counter.midY - counter.height * 0.22),
                        CGPoint(x: counter.minX + counter.width * share + 6, y: counter.midY - counter.height * 0.22)], Theme.Palette.metal, 2)
            }
            // A neat stack of bars on the counter
            for (row, count) in [(0, 3), (1, 2)] {
                for index in 0..<count {
                    let barW = counter.width * 0.16, barH = counter.height * 0.16
                    let x = counter.minX + counter.width * 0.3 + CGFloat(index) * barW * 1.05 + CGFloat(row) * barW * 0.5
                    k.block(CGRect(x: x, y: counter.minY - barH * CGFloat(row + 1) - 2, width: barW, height: barH),
                            body: accent.opacity(0.85), top: accent, depth: 0.05)
                }
            }

        case "gym":
            k.fill([CGPoint(x: k.floorX(0.22, 0.25), y: k.floorY(0.25)), CGPoint(x: k.floorX(0.72, 0.25), y: k.floorY(0.25)),
                    CGPoint(x: k.floorX(0.74, 0.7), y: k.floorY(0.7)), CGPoint(x: k.floorX(0.2, 0.7), y: k.floorY(0.7))], accent.opacity(0.22))
            let pad = k.box(u0: 0.3, u1: 0.62, t: 0.45, height: 0.025, lift: 0.045, body: Theme.Palette.fabric, top: accent.opacity(0.75), depth: 0.1)
            for share in [0.15, 0.85] {
                let x = pad.minX + pad.width * share
                k.line([CGPoint(x: x, y: pad.maxY), CGPoint(x: x, y: k.floorY(0.45))], Theme.Palette.metal, 3)
            }
            // Weight rack
            let left = k.floorX(0.04, 0.03), right = k.floorX(0.24, 0.03), floor = k.floorY(0.03), top = floor - h * 0.2 * k.scale(0.03)
            k.line([CGPoint(x: left, y: floor), CGPoint(x: left, y: top)], Theme.Palette.metal, 3)
            k.line([CGPoint(x: right, y: floor), CGPoint(x: right, y: top)], Theme.Palette.metal, 3)
            for (row, radius) in [(0.3, 9.0), (0.65, 7.0)] {
                let y = top + (floor - top) * row
                k.line([CGPoint(x: left, y: y), CGPoint(x: right, y: y)], Theme.Palette.metal.opacity(0.7), 2)
                for share in [0.25, 0.75] {
                    let x = left + (right - left) * share
                    k.oval(CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2), Theme.Palette.furnitureShade)
                    k.ring(CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2), accent.opacity(0.6), 1.5)
                }
            }
            // A dumbbell on the floor
            let y = k.floorY(0.78), x = k.floorX(0.2, 0.78)
            k.line([CGPoint(x: x - 14, y: y), CGPoint(x: x + 14, y: y)], Theme.Palette.metal, 3)
            for dx in [-14.0, 14.0] { k.oval(CGRect(x: x + dx - 5, y: y - 9, width: 10, height: 18), Theme.Palette.furnitureShade) }

        case "kitchen":
            let counter = k.box(u0: 0.0, u1: 1.0, t: 0.0, height: 0.11, depth: 0.06)
            for share in [0.12, 0.2, 0.78] {
                k.rounded(CGRect(x: counter.minX + counter.width * share, y: counter.minY - h * 0.035, width: counter.width * 0.05, height: h * 0.035),
                          3, share == 0.78 ? Theme.Palette.metal : accent.opacity(0.7))
            }
            let island = k.box(u0: 0.18, u1: 0.68, t: 0.38, height: 0.12, top: Theme.Palette.metal.opacity(0.75))
            k.line([CGPoint(x: island.minX + 2, y: island.minY + 1), CGPoint(x: island.maxX - 2, y: island.minY + 1)], accent.opacity(0.8 * k.glow), 2)
            for u in [0.3, 0.52] {
                let s = k.scale(0.74), x = k.floorX(u, 0.74), floor = k.floorY(0.74)
                k.line([CGPoint(x: x, y: floor), CGPoint(x: x, y: floor - h * 0.08 * s)], Theme.Palette.metal, 2.5)
                k.line([CGPoint(x: x - w * 0.03 * s, y: floor - h * 0.03 * s), CGPoint(x: x + w * 0.03 * s, y: floor - h * 0.03 * s)], Theme.Palette.metal, 1.5)
                k.oval(CGRect(x: x - w * 0.05 * s, y: floor - h * 0.095 * s, width: w * 0.1 * s, height: h * 0.025 * s), accent.opacity(0.85))
            }

        case "wardrobe":
            let left = k.floorX(0.06, 0.08), right = k.floorX(0.5, 0.08), floor = k.floorY(0.08), top = floor - h * 0.24 * k.scale(0.08)
            k.line([CGPoint(x: left, y: floor), CGPoint(x: left, y: top)], Theme.Palette.metal, 2.5)
            k.line([CGPoint(x: right, y: floor), CGPoint(x: right, y: top)], Theme.Palette.metal, 2.5)
            k.line([CGPoint(x: left, y: top), CGPoint(x: right, y: top)], Theme.Palette.metal, 2.5)
            let shades = [accent.opacity(0.85), Theme.Palette.fabric, accent.opacity(0.55), Theme.Palette.furnitureTop, accent.opacity(0.7)]
            for (index, colour) in shades.enumerated() {
                let x = left + (right - left) * (0.12 + CGFloat(index) * 0.19), width = (right - left) * 0.16
                k.line([CGPoint(x: x, y: top), CGPoint(x: x, y: top + 6)], Theme.Palette.metal, 1.2)
                k.fill([CGPoint(x: x - width * 0.35, y: top + 6), CGPoint(x: x + width * 0.35, y: top + 6),
                        CGPoint(x: x + width * 0.5, y: top + (floor - top) * (index.isMultiple(of: 2) ? 0.62 : 0.5)),
                        CGPoint(x: x - width * 0.5, y: top + (floor - top) * (index.isMultiple(of: 2) ? 0.62 : 0.5))], colour)
            }
            let mirror = CGRect(x: k.floorX(0.64, 0.02), y: k.floorY(0.02) - h * 0.27 * k.scale(0.02), width: k.floorX(0.84, 0.02) - k.floorX(0.64, 0.02),
                                height: h * 0.27 * k.scale(0.02))
            k.rounded(mirror.insetBy(dx: -3, dy: -3), mirror.width / 2, Theme.Palette.hullShade)
            k.context.fill(Path(roundedRect: mirror, cornerRadius: mirror.width / 2), with: .linearGradient(
                Gradient(colors: [Theme.Palette.hullShade.mix(with: Theme.Palette.metal, by: 0.55, in: .device), Theme.Palette.hull]),
                startPoint: CGPoint(x: mirror.minX, y: mirror.minY),
                endPoint: CGPoint(x: mirror.maxX, y: mirror.maxY)))
            k.box(u0: 0.36, u1: 0.54, t: 0.6, height: 0.05, body: Theme.Palette.fabric, top: accent.opacity(0.7))

        case "quarters":
            let head = k.box(u0: 0.1, u1: 0.66, t: 0.0, height: 0.16, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop, depth: 0.03)
            k.line([CGPoint(x: head.minX + 6, y: head.minY + head.height * 0.25), CGPoint(x: head.maxX - 6, y: head.minY + head.height * 0.25)], accent.opacity(0.7 * k.glow), 2)
            let frame = k.box(u0: 0.1, u1: 0.66, t: 0.42, height: 0.06)
            let mattress = k.box(u0: 0.11, u1: 0.65, t: 0.42, height: 0.035, lift: 0.06, body: Theme.Palette.furnitureTop,
                                 top: Theme.Palette.textPrimary.opacity(0.75), depth: 0.42)
            // Pillows at the head, the blanket over the foot
            for share in [0.1, 0.55] {
                k.rounded(CGRect(x: mattress.minX + mattress.width * share, y: mattress.minY - mattress.height * 2.4,
                                 width: mattress.width * 0.35, height: mattress.height * 0.9), 5, Theme.Palette.textPrimary.opacity(0.9))
            }
            k.fill([CGPoint(x: mattress.minX, y: mattress.minY - mattress.height * 1.0), CGPoint(x: mattress.maxX, y: mattress.minY - mattress.height * 1.0),
                    CGPoint(x: mattress.maxX, y: frame.minY + 2), CGPoint(x: mattress.minX, y: frame.minY + 2)], accent.opacity(0.85))
            k.box(u0: 0.74, u1: 0.9, t: 0.04, height: 0.07)
            k.plant(u: 0.82, t: 0.04, height: 0.12)

        case "rec":
            k.oval(CGRect(x: k.floorX(0.1, 0.55), y: k.floorY(0.38), width: k.floorX(0.78, 0.55) - k.floorX(0.1, 0.55), height: k.floorY(0.8) - k.floorY(0.38)),
                   accent.opacity(0.18))
            k.box(u0: 0.12, u1: 0.72, t: 0.18, height: 0.12, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop, depth: 0.08)
            k.box(u0: 0.12, u1: 0.72, t: 0.36, height: 0.05, body: Theme.Palette.fabric, top: accent.opacity(0.7), depth: 0.3)
            k.box(u0: 0.08, u1: 0.14, t: 0.36, height: 0.08, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop)
            k.box(u0: 0.7, u1: 0.76, t: 0.36, height: 0.08, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop)
            let table = k.box(u0: 0.28, u1: 0.56, t: 0.66, height: 0.035, body: Theme.Palette.furnitureShade, top: Theme.Palette.track)
            k.rounded(CGRect(x: table.midX - 10, y: table.minY - 6, width: 20, height: 8), 4, accent.opacity(0.85))

        case "observatory":
            let s = k.scale(0.42), x = k.floorX(0.46, 0.42), floor = k.floorY(0.42), apex = CGPoint(x: x, y: floor - h * 0.14 * s)
            for dx in [-0.07, 0.0, 0.07] {
                k.line([apex, CGPoint(x: x + w * dx * s, y: floor + (dx == 0 ? -2 : 0))], Theme.Palette.metal, 2.5)
            }
            var tube = k.context
            tube.translateBy(x: apex.x, y: apex.y)
            tube.rotate(by: .degrees(-32))
            let length = w * 0.3 * s, girth = h * 0.035 * s
            tube.fill(Path(roundedRect: CGRect(x: -length * 0.35, y: -girth / 2, width: length, height: girth), cornerRadius: girth / 2),
                      with: .color(Theme.Palette.furnitureTop))
            tube.fill(Path(CGRect(x: length * 0.45, y: -girth / 2, width: 3, height: girth)), with: .color(accent.opacity(0.9)))
            tube.fill(Path(roundedRect: CGRect(x: -length * 0.42, y: -girth * 0.3, width: length * 0.1, height: girth * 0.6), cornerRadius: 2),
                      with: .color(Theme.Palette.metal))
            k.plant(u: 0.12, t: 0.12, height: 0.16)

        case "library":
            let shelf = k.box(u0: 0.02, u1: 0.4, t: 0.0, height: 0.3, depth: 0.05)
            let palette = [accent.opacity(0.85), Theme.Palette.fabric, Theme.Palette.metal.opacity(0.8), accent.opacity(0.55), Theme.Palette.furnitureTop]
            for row in 0..<3 {
                let bottom = shelf.minY + shelf.height * CGFloat(row + 1) / 3 - 3
                k.line([CGPoint(x: shelf.minX + 2, y: bottom + 1.5), CGPoint(x: shelf.maxX - 2, y: bottom + 1.5)], Theme.Palette.furnitureShade, 3)
                var x = shelf.minX + 5
                var index = row
                while x < shelf.maxX - 8 {
                    let width = shelf.width * (0.05 + 0.02 * CGFloat(index % 3)), height = shelf.height / 3 * (0.6 + 0.12 * CGFloat(index % 3))
                    k.rounded(CGRect(x: x, y: bottom - height, width: width, height: height), 1, palette[index % palette.count])
                    x += width + 1.5
                    index += 2
                }
            }
            k.box(u0: 0.44, u1: 0.72, t: 0.36, height: 0.13, body: Theme.Palette.fabric, top: Theme.Palette.furnitureTop, depth: 0.06)
            k.box(u0: 0.42, u1: 0.74, t: 0.5, height: 0.05, body: Theme.Palette.fabric, top: accent.opacity(0.7), depth: 0.25)
            let s = k.scale(0.62), x = k.floorX(0.86, 0.62), floor = k.floorY(0.62)
            k.line([CGPoint(x: x, y: floor), CGPoint(x: x, y: floor - h * 0.08 * s)], Theme.Palette.metal, 2.5)
            k.oval(CGRect(x: x - w * 0.06 * s, y: floor - h * 0.095 * s, width: w * 0.12 * s, height: h * 0.03 * s), Theme.Palette.furnitureTop)

        default:
            k.box(u0: 0.3, u1: 0.6, t: 0.3, height: 0.08)
        }
    }
}
