import SwiftUI

/// Looking into a room through its window: a cutaway box with walls, floor, ceiling lamp and a back
/// window showing the time of day, the room's furniture, its crew seat, and its data floating in the air.
/// `parallax` runs -1…1 as the room swings past the front, so the back wall slides and the room feels deep.
struct RoomInteriorView: View {
    let room: RoomSummary
    let dayPart: DayPart
    var parallax: CGFloat = 0
    var showsData = true

    private var colour: Color { Color(hex: room.theme?.colour) }
    private var lit: Bool { room.state == .on }

    var body: some View {
        GeometryReader { proxy in
            let size = proxy.size
            let box = BackWall(size: size, parallax: parallax)
            ZStack {
                shell(box: box)
                furniture(box: box, size: size)
                if showsData, let highlights = room.glance?.highlights, !highlights.isEmpty {
                    FloatingData(highlights: Array(highlights.prefix(3)), tint: colour)
                        // Hung just below the lamp, a little left of centre so the room's centrepiece peeks out.
                        .frame(width: size.width * 0.66, height: size.height * 0.6, alignment: .top)
                        .position(x: box.rect.midX - size.width * 0.05, y: size.height * (0.19 + 0.3))
                }
                if !lit {
                    Theme.Palette.roomShadow.opacity(0.45)
                }
            }
            .frame(width: size.width, height: size.height)
        }
        .saturation(room.state == .dimmed ? 0.25 : 1)
    }

    // MARK: Walls, floor, ceiling, back window, lamp

    private func shell(box: BackWall) -> some View {
        let colour = colour, lit = lit, dayPart = dayPart
        return Canvas { context, size in
            let w = size.width, h = size.height, r = box.rect
            let tl = CGPoint(x: r.minX, y: r.minY), tr = CGPoint(x: r.maxX, y: r.minY)
            let bl = CGPoint(x: r.minX, y: r.maxY), br = CGPoint(x: r.maxX, y: r.maxY)

            func quad(_ points: [CGPoint]) -> Path {
                var path = Path()
                path.addLines(points)
                path.closeSubpath()
                return path
            }
            func paint(_ path: Path, base: Color, tint: Double, shade: Double = 0) {
                context.fill(path, with: .color(base))
                context.fill(path, with: .color(colour.opacity(tint)))
                if shade > 0 { context.fill(path, with: .color(Theme.Palette.roomShadow.opacity(shade))) }
            }

            // Ceiling, side walls, floor and back wall
            paint(quad([.zero, CGPoint(x: w, y: 0), tr, tl]), base: Theme.Palette.hullShade, tint: 0.14)
            paint(quad([.zero, tl, bl, CGPoint(x: 0, y: h)]), base: Theme.Palette.surface, tint: 0.26, shade: 0.28)
            paint(quad([CGPoint(x: w, y: 0), tr, br, CGPoint(x: w, y: h)]), base: Theme.Palette.surface, tint: 0.26, shade: 0.18)
            paint(quad([CGPoint(x: 0, y: h), CGPoint(x: w, y: h), br, bl]), base: Theme.Palette.surfaceRaised, tint: 0.16)
            paint(Path(r), base: Theme.Palette.surface, tint: 0.38)

            // Floorboards running back towards the wall
            for step in 1..<6 {
                let t = CGFloat(step) / 6
                var board = Path()
                board.move(to: CGPoint(x: r.minX + r.width * t, y: r.maxY))
                board.addLine(to: CGPoint(x: w * t, y: h))
                context.stroke(board, with: .color(Theme.Palette.textPrimary.opacity(0.05)), lineWidth: 1)
            }
            // Skirting along the back wall, and the room's edges
            var skirting = Path()
            skirting.move(to: bl)
            skirting.addLine(to: br)
            context.stroke(skirting, with: .color(colour.opacity(0.7)), lineWidth: 2)
            for corner in [(CGPoint.zero, tl), (CGPoint(x: w, y: 0), tr), (CGPoint(x: 0, y: h), bl), (CGPoint(x: w, y: h), br)] {
                var edge = Path()
                edge.move(to: corner.0)
                edge.addLine(to: corner.1)
                context.stroke(edge, with: .color(Theme.Palette.roomShadow.opacity(0.35)), lineWidth: 1)
            }

            // The back window: today's sky
            let pane = CGRect(x: r.minX + r.width * 0.07, y: r.minY + r.height * 0.1, width: r.width * 0.26, height: r.height * 0.36)
            let paneShape = Path(roundedRect: pane, cornerRadius: 6)
            context.fill(paneShape, with: .linearGradient(Gradient(colors: dayPart.sky),
                                                          startPoint: CGPoint(x: pane.midX, y: pane.minY),
                                                          endPoint: CGPoint(x: pane.midX, y: pane.maxY)))
            switch dayPart {
            case .night:
                for (x, y) in [(0.2, 0.25), (0.7, 0.15), (0.5, 0.55), (0.82, 0.62), (0.3, 0.78)] {
                    let star = CGRect(x: pane.minX + pane.width * x, y: pane.minY + pane.height * y, width: 2, height: 2)
                    context.fill(Path(ellipseIn: star), with: .color(Theme.Palette.Sky.star))
                }
            case .morning, .day, .evening:
                let height: CGFloat = dayPart == .day ? 0.2 : 0.62
                let sun = CGRect(x: pane.minX + pane.width * 0.55, y: pane.minY + pane.height * height, width: pane.width * 0.28, height: pane.width * 0.28)
                context.fill(Path(ellipseIn: sun), with: .color(Theme.Palette.Sky.sun.opacity(0.9)))
            }
            var mullion = Path()
            mullion.move(to: CGPoint(x: pane.midX, y: pane.minY))
            mullion.addLine(to: CGPoint(x: pane.midX, y: pane.maxY))
            mullion.move(to: CGPoint(x: pane.minX, y: pane.midY))
            mullion.addLine(to: CGPoint(x: pane.maxX, y: pane.midY))
            context.stroke(mullion, with: .color(Theme.Palette.hull), lineWidth: 2)
            context.stroke(paneShape, with: .color(Theme.Palette.hull), lineWidth: 3)

            // Ceiling lamp and its pool of light
            let lampX = r.midX + (w / 2 - r.midX) * 0.5
            var cord = Path()
            cord.move(to: CGPoint(x: lampX, y: 0))
            cord.addLine(to: CGPoint(x: lampX, y: h * 0.08))
            context.stroke(cord, with: .color(Theme.Palette.hull), lineWidth: 2)
            let shade = CGRect(x: lampX - w * 0.06, y: h * 0.08, width: w * 0.12, height: w * 0.12)
            var shadePath = Path()
            shadePath.addArc(center: CGPoint(x: shade.midX, y: shade.maxY), radius: shade.width / 2,
                             startAngle: .degrees(180), endAngle: .degrees(0), clockwise: false)
            shadePath.closeSubpath()
            context.fill(shadePath, with: .color(colour.opacity(0.9)))
            if lit {
                context.fill(Path(CGRect(origin: .zero, size: size)), with: .radialGradient(
                    Gradient(colors: [Theme.Palette.lamp.opacity(0.22), Theme.Palette.lamp.opacity(0)]),
                    center: CGPoint(x: lampX, y: shade.maxY), startRadius: 0, endRadius: h * 0.6))
            }
        }
    }

    // MARK: Furniture and crew

    private func furniture(box: BackWall, size: CGSize) -> some View {
        let w = size.width, h = size.height, r = box.rect
        let props = RoomArt.props(for: room.key)
        let centrepiece = w * 0.2
        return ZStack {
            // The room's centrepiece stands against the back wall
            Image(systemName: RoomArt.symbol(for: room.key))
                .font(.system(size: centrepiece, weight: .bold))
                .foregroundStyle(Theme.Palette.textPrimary.opacity(0.92))
                .shadow(color: colour.opacity(lit ? 0.9 : 0), radius: 14)
                .position(x: r.maxX - r.width * 0.2, y: r.maxY - centrepiece * 0.6)
            // Smaller things nearer the front, sliding a little faster than the back wall
            if let near = props.first {
                Image(systemName: near)
                    .font(.system(size: w * 0.11))
                    .foregroundStyle(Theme.Palette.textPrimary.opacity(0.6))
                    .position(x: w * 0.18 + parallax * w * 0.05, y: h * 0.86)
            }
            if props.count > 1 {
                Image(systemName: props[1])
                    .font(.system(size: w * 0.075))
                    .foregroundStyle(Theme.Palette.textPrimary.opacity(0.45))
                    .position(x: r.minX + r.width * 0.12, y: r.maxY - w * 0.05)
            }
            // The crew seat: their bubble for now, their character once crew customisation lands
            VStack(spacing: 2) {
                CrewBubble(crew: room.crew, size: w * 0.15)
                Ellipse().fill(Theme.Palette.roomShadow.opacity(0.35)).frame(width: w * 0.13, height: w * 0.025)
            }
            .position(x: w * 0.8 + parallax * w * 0.06, y: h * 0.84)
        }
    }
}

/// Where the back wall sits inside the window; it slides opposite the turn to give the room depth.
private struct BackWall {
    let rect: CGRect

    init(size: CGSize, parallax: CGFloat) {
        let shift = -parallax * size.width * 0.08
        rect = CGRect(x: size.width * 0.16 + shift, y: size.height * 0.13,
                      width: size.width * 0.68, height: size.height * 0.53)
    }
}

/// The room's data hanging in the air like little glowing panels.
struct FloatingData: View {
    let highlights: [Highlight]
    let tint: Color
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var bob = false

    var body: some View {
        VStack(spacing: Theme.Space.s) {
            ForEach(Array(highlights.enumerated()), id: \.offset) { index, item in
                panel(item)
                    .offset(x: index.isMultiple(of: 2) ? -6 : 6, y: bob ? -3 : 3)
                    .animation(reduceMotion ? nil : .easeInOut(duration: 2.2 + Double(index) * 0.4).repeatForever(autoreverses: true), value: bob)
            }
        }
        .onAppear { bob = true }
    }

    private func panel(_ item: Highlight) -> some View {
        HStack(spacing: Theme.Space.s) {
            if let symbol = item.symbol, !symbol.isEmpty {
                Image(systemName: symbol).font(.system(size: 14, weight: .semibold)).foregroundStyle(tint)
                    .frame(width: 18)
            }
            VStack(alignment: .leading, spacing: 1) {
                Text(item.label.uppercased()).font(Theme.Font.holoLabel).tracking(0.8).foregroundStyle(Theme.Palette.textSecondary)
                Text(item.value).font(Theme.Font.holoValue).foregroundStyle(Theme.Palette.textPrimary).lineLimit(1)
                if let progress = item.progress {
                    ProgressView(value: Double(max(0, min(progress, 100))), total: 100).tint(tint).scaleEffect(y: 0.6)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, Theme.Space.s + 2).padding(.vertical, Theme.Space.s - 2)
        .background(Theme.Palette.holo, in: RoundedRectangle(cornerRadius: Theme.Radius.holo, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.holo, style: .continuous).strokeBorder(Theme.Palette.holoEdge, lineWidth: 1))
        .shadow(color: tint.opacity(0.45), radius: 8)
    }
}
