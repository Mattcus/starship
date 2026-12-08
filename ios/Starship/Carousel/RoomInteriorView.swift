import SwiftUI

/// Looking into a room on the ship: an enclosed space with graphite walls, cove lighting in the room's colour,
/// a polished floor, the room's own furniture and its information on a display on the back wall.
/// `parallax` runs -1…1 as the room swings past the front, so the back wall slides and the room feels deep.
struct RoomInteriorView: View {
    let room: RoomSummary
    let dayPart: DayPart
    var parallax: CGFloat = 0
    var showsData = true

    private var colour: Color { Color(hex: room.theme?.colour) }
    private var glow: Double { room.state == .on ? dayPart.ambient : 0.25 }

    var body: some View {
        GeometryReader { proxy in
            let size = proxy.size
            let back = BackWall(size: size, parallax: parallax).rect
            ZStack {
                shell(back: back)
                furniture(back: back)
                if showsData, let highlights = room.glance?.highlights, !highlights.isEmpty {
                    RoomDisplay(key: room.key, highlights: highlights, tint: colour)
                        .frame(width: back.width * 0.9, height: back.height * 0.58, alignment: .top)
                        .position(x: back.midX, y: back.minY + back.height * 0.06 + back.height * 0.29)
                }
                if room.crewSeat != nil {  // the Bridge is the captain's: no crew seat there
                    CrewSpot(crew: room.crew, size: size.width * 0.14, speaking: showsData && room.note != nil)
                        .position(x: size.width * 0.82 + parallax * size.width * 0.04, y: size.height * 0.85)
                }
                if showsData, room.crew != nil, let note = room.note {
                    NoteBubble(text: note.text, tint: colour)
                        .frame(width: size.width * 0.62, alignment: .trailing)
                        .position(x: size.width * 0.6 + parallax * size.width * 0.04, y: size.height * 0.72)
                }
                if room.state != .on {
                    Theme.Palette.roomShadow.opacity(0.4)
                }
            }
            .frame(width: size.width, height: size.height)
        }
        .saturation(room.state == .dimmed ? 0.3 : 1)
    }

    // MARK: The room's shell

    private func shell(back r: CGRect) -> some View {
        let colour = colour, glow = glow, key = room.key
        return Canvas { context, size in
            Self.paintShell(context, size: size, back: r, colour: colour, glow: glow, key: key)
        }
    }

    /// The empty room: ceiling, walls, floor, the back wall's pattern and the lights. `parts` lets the art
    /// export draw the shell and the back-wall pattern apart (`docs/art-assets.md`).
    static func paintShell(_ context: GraphicsContext, size: CGSize, back r: CGRect, colour: Color, glow: Double, key: String,
                           parts: Set<ShellPart> = Set(ShellPart.allCases)) {
        let pattern = WallPattern.of(key)
        let w = size.width, h = size.height
        let tl = CGPoint(x: r.minX, y: r.minY), tr = CGPoint(x: r.maxX, y: r.minY)
        let bl = CGPoint(x: r.minX, y: r.maxY), br = CGPoint(x: r.maxX, y: r.maxY)
        func quad(_ points: [CGPoint]) -> Path {
            var path = Path()
            path.addLines(points)
            path.closeSubpath()
            return path
        }
        func stroke(_ from: CGPoint, _ to: CGPoint, _ colour: Color, _ width: CGFloat) {
            var path = Path()
            path.move(to: from)
            path.addLine(to: to)
            context.stroke(path, with: .color(colour), lineWidth: width)
        }

        let floor = quad([CGPoint(x: 0, y: h), CGPoint(x: w, y: h), br, bl])
        // Ceiling, side walls, floor, back wall
        if parts.contains(.surfaces) {
        context.fill(quad([.zero, CGPoint(x: w, y: 0), tr, tl]), with: .color(Theme.Palette.ceiling))
        context.fill(quad([.zero, tl, bl, CGPoint(x: 0, y: h)]), with: .linearGradient(
            Gradient(colors: [Theme.Palette.wallShade, Theme.Palette.wall]), startPoint: .zero, endPoint: CGPoint(x: r.minX, y: 0)))
        context.fill(quad([CGPoint(x: w, y: 0), tr, br, CGPoint(x: w, y: h)]), with: .linearGradient(
            Gradient(colors: [Theme.Palette.wallShade, Theme.Palette.wall]), startPoint: CGPoint(x: w, y: 0), endPoint: CGPoint(x: r.maxX, y: 0)))
        context.fill(floor, with: .color(Theme.Palette.floor))
        }
        if parts.contains(.lights) {
            context.fill(floor, with: .linearGradient(Gradient(colors: [colour.opacity(0.22 * glow), colour.opacity(0)]),
                                                      startPoint: CGPoint(x: 0, y: r.maxY), endPoint: CGPoint(x: 0, y: h)))
        }
        if parts.contains(.surfaces) {
            context.fill(Path(r), with: .linearGradient(Gradient(colors: [Theme.Palette.wall, Theme.Palette.wallShade]),
                                                       startPoint: tl, endPoint: bl))
        }

        // The back wall's own pattern, so each room feels like its own place
        if parts.contains(.pattern) {
            var wall = context
            wall.clip(to: Path(r))
            pattern.draw(in: wall, rect: r, colour: colour, glow: glow)
        }
        // Cove light washing down the back wall from the ceiling
        if parts.contains(.lights) {
        context.fill(Path(CGRect(x: r.minX, y: r.minY, width: r.width, height: r.height * 0.4)), with: .linearGradient(
            Gradient(colors: [colour.opacity(0.3 * glow), colour.opacity(0)]), startPoint: tl, endPoint: CGPoint(x: r.minX, y: r.minY + r.height * 0.4)))

        }

        // Floor seams running back to the wall
        if parts.contains(.surfaces) {
        for step in 1..<4 {
            let t = CGFloat(step) / 4
            stroke(CGPoint(x: r.minX + r.width * t, y: r.maxY), CGPoint(x: w * t, y: h), Theme.Palette.seamLight, 1)
        }
        // The room's edges, and lines of light where the ceiling and floor meet the walls
        for (from, to) in [(CGPoint.zero, tl), (CGPoint(x: w, y: 0), tr), (CGPoint(x: 0, y: h), bl), (CGPoint(x: w, y: h), br)] {
            stroke(from, to, Theme.Palette.seam, 1)
        }
        }
        guard parts.contains(.lights) else { return }
        stroke(.zero, tl, colour.opacity(0.45 * glow), 1.5)
        stroke(CGPoint(x: w, y: 0), tr, colour.opacity(0.45 * glow), 1.5)
        stroke(tl, tr, colour.opacity(0.95 * glow), 2.5)
        stroke(bl, br, colour.opacity(0.6 * glow), 1.5)
    }

    private func furniture(back: CGRect) -> some View {
        let colour = colour, glow = glow, key = room.key, decor = room.decor ?? []
        return Canvas { context, size in
            let sketch = Sketch(context: context, size: size, back: back, accent: colour, glow: glow)
            Furniture.draw(key, in: sketch)
            Decor.draw(decor, in: sketch)
        }
    }
}

/// The empty room's parts, so the art export can draw them apart.
nonisolated enum ShellPart: CaseIterable, Sendable { case surfaces, pattern, lights }

/// Where the back wall sits inside the opening; it slides opposite the turn to give the room depth.
struct BackWall {
    let rect: CGRect

    init(size: CGSize, parallax: CGFloat) {
        let shift = -parallax * size.width * 0.08
        rect = CGRect(x: size.width * 0.15 + shift, y: size.height * 0.1,
                      width: size.width * 0.7, height: size.height * 0.56)
    }
}

/// The back-wall finish that gives each room its character.
nonisolated enum WallPattern {
    case panels(Int), ribs(Int), grid(Int, Int), ring(stars: Bool), hatch, slats

    static func of(_ key: String) -> WallPattern {
        switch key {
        case "bridge": .ribs(5)
        case "navigation": .ring(stars: false)
        case "studio": .panels(4)
        case "comms": .grid(6, 4)
        case "shuttle": .hatch
        case "vault": .grid(3, 3)
        case "gym": .slats
        case "kitchen": .grid(8, 5)
        case "wardrobe": .panels(6)
        case "quarters": .panels(2)
        case "rec": .ribs(3)
        case "observatory": .ring(stars: true)
        case "library": .panels(5)
        default: .panels(3)
        }
    }

    func draw(in context: GraphicsContext, rect r: CGRect, colour: Color, glow: Double) {
        func seam(_ from: CGPoint, _ to: CGPoint) {
            var dark = Path(), light = Path()
            dark.move(to: from)
            dark.addLine(to: to)
            light.move(to: CGPoint(x: from.x + 1, y: from.y + 1))
            light.addLine(to: CGPoint(x: to.x + 1, y: to.y + 1))
            context.stroke(dark, with: .color(Theme.Palette.seam), lineWidth: 1)
            context.stroke(light, with: .color(Theme.Palette.seamLight), lineWidth: 1)
        }
        switch self {
        case .panels(let count):
            for index in 1..<count {
                let x = r.minX + r.width * CGFloat(index) / CGFloat(count)
                seam(CGPoint(x: x, y: r.minY), CGPoint(x: x, y: r.maxY))
            }
        case .ribs(let count):
            for index in 1...count {
                let y = r.minY + r.height * CGFloat(index) / CGFloat(count + 1)
                seam(CGPoint(x: r.minX, y: y), CGPoint(x: r.maxX, y: y))
            }
        case .grid(let columns, let rows):
            for index in 1..<columns {
                let x = r.minX + r.width * CGFloat(index) / CGFloat(columns)
                seam(CGPoint(x: x, y: r.minY), CGPoint(x: x, y: r.maxY))
            }
            for index in 1..<rows {
                let y = r.minY + r.height * CGFloat(index) / CGFloat(rows)
                seam(CGPoint(x: r.minX, y: y), CGPoint(x: r.maxX, y: y))
            }
        case .ring(let stars):
            let d = min(r.width, r.height) * 0.95
            let circle = CGRect(x: r.midX - d / 2, y: r.minY + r.height * 0.04, width: d, height: d)
            context.fill(Path(ellipseIn: circle), with: .color(Theme.Palette.wallShade))
            if stars {
                for (x, y) in [(0.3, 0.25), (0.62, 0.18), (0.45, 0.5), (0.75, 0.42), (0.22, 0.62), (0.55, 0.72), (0.82, 0.66), (0.38, 0.85)] {
                    let star = CGRect(x: circle.minX + circle.width * x, y: circle.minY + circle.height * y, width: 2.5, height: 2.5)
                    context.fill(Path(ellipseIn: star), with: .color(Theme.Palette.textPrimary.opacity(0.7)))
                }
            }
            context.stroke(Path(ellipseIn: circle), with: .color(colour.opacity(0.55 * glow)), lineWidth: 1.5)
            context.stroke(Path(ellipseIn: circle.insetBy(dx: d * 0.12, dy: d * 0.12)), with: .color(Theme.Palette.seamLight), lineWidth: 1)
        case .hatch:
            let door = CGRect(x: r.midX - r.width * 0.28, y: r.minY + r.height * 0.12, width: r.width * 0.56, height: r.height * 0.88)
            let shape = Path(roundedRect: door, cornerRadius: door.width * 0.18)
            context.fill(shape, with: .color(Theme.Palette.wallShade))
            context.stroke(shape, with: .color(Theme.Palette.seam), lineWidth: 2)
            var stripes = context
            let band = door.height * 0.1
            stripes.clip(to: Path(CGRect(x: door.minX, y: door.maxY - band, width: door.width, height: band)))
            var x = door.minX - band
            while x < door.maxX {
                var stripe = Path()
                stripe.addLines([CGPoint(x: x, y: door.maxY), CGPoint(x: x + 8, y: door.maxY),
                                 CGPoint(x: x + 8 + band, y: door.maxY - band), CGPoint(x: x + band, y: door.maxY - band)])
                stripe.closeSubpath()
                stripes.fill(stripe, with: .color(colour.opacity(0.55 * glow)))
                x += 16
            }
            seam(CGPoint(x: door.midX, y: door.minY + 4), CGPoint(x: door.midX, y: door.maxY - band))
        case .slats:
            var x = r.minX - r.height
            while x < r.maxX {
                seam(CGPoint(x: x, y: r.maxY), CGPoint(x: x + r.height * 0.6, y: r.minY))
                x += r.width / 7
            }
        }
    }
}

/// The crew member's latest word, as a speech bubble pointing down at them.
private struct NoteBubble: View {
    let text: String
    let tint: Color

    var body: some View {
        Text(text)
            .font(Theme.Font.displayValue)
            .foregroundStyle(Theme.Palette.textPrimary)
            .lineLimit(3)
            .padding(.horizontal, 10).padding(.vertical, 7)
            .background(Theme.Palette.display, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(tint.opacity(0.7), lineWidth: 1))
            .overlay(alignment: .bottomTrailing) {
                Image(systemName: "arrowtriangle.down.fill")
                    .font(.system(size: 10))
                    .foregroundStyle(Theme.Palette.display)
                    .offset(x: -18, y: 8)
            }
            .accessibilityLabel("Crew note: \(text)")
    }
}

/// Where the crew member stands in their room: their bust, smiling when they have something to say.
private struct CrewSpot: View {
    let crew: CrewInfo?
    let size: CGFloat
    var speaking = false

    var body: some View {
        VStack(spacing: -size * 0.12) {
            if let crew {
                AvatarView(spec: LookBook.shared.look(for: crew), expression: speaking ? .happy : .neutral)
                    .frame(width: size * 1.5, height: size * 1.5)
                    .accessibilityElement()
                    .accessibilityLabel("\(crew.name), \(crew.role)")
            } else {
                CrewBubble(crew: nil, size: size)
            }
            Ellipse().fill(Theme.Palette.roomShadow.opacity(0.4)).frame(width: size * 1.1, height: size * 0.18)
        }
    }
}
