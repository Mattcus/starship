import SwiftUI

/// One section of the round, turning building: a striped canopy with marquee bulbs on top,
/// pillars either side, the room's window in the middle and a name plate underneath.
struct BuildingSection: View {
    let room: RoomSummary
    let dayPart: DayPart
    let parallax: CGFloat
    let isFront: Bool

    private var colour: Color { Color(hex: room.theme?.colour) }

    var body: some View {
        GeometryReader { proxy in
            let w = proxy.size.width, h = proxy.size.height
            let canopy = h * 0.09, plinth = h * 0.075, pillar = w * 0.045
            VStack(spacing: 0) {
                Canopy(colour: colour, lit: room.state != .off)
                    .frame(height: canopy)
                HStack(spacing: 0) {
                    Pillar().frame(width: pillar)
                    RoomInteriorView(room: room, dayPart: dayPart, parallax: parallax, showsData: abs(parallax) < 0.5)
                        .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.window, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: Theme.Radius.window, style: .continuous)
                                .strokeBorder(Theme.Palette.hullShade, lineWidth: 4)
                        )
                        .overlay(alignment: .topTrailing) { Badge(count: room.glance?.badge ?? 0).padding(Theme.Space.s + 2) }
                    Pillar().frame(width: pillar)
                }
                Plinth(name: room.name, colour: colour)
                    .frame(height: plinth)
            }
            .frame(width: w, height: h)
        }
        .shadow(color: Theme.Palette.roomShadow.opacity(isFront ? 0.45 : 0.25), radius: isFront ? 20 : 8, y: 8)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityText)
    }

    private var accessibilityText: String {
        let facts = (room.glance?.highlights ?? []).map { "\($0.label): \($0.value)" }
        return ([room.name, room.glance?.line ?? ""] + facts).filter { !$0.isEmpty }.joined(separator: ". ")
    }
}

/// The fairground canopy: a lintel of bulbs that twinkle in turn, with striped scallops hanging below.
private struct Canopy: View {
    let colour: Color
    let lit: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        GeometryReader { proxy in
            let w = proxy.size.width, h = proxy.size.height
            let lintel = h * 0.5
            let colour = colour, lit = lit, reduceMotion = reduceMotion
            TimelineView(.periodic(from: .now, by: 0.7)) { timeline in
                let tick = Int(timeline.date.timeIntervalSinceReferenceDate / 0.7)
                Canvas { context, _ in
                    context.fill(Path(CGRect(x: 0, y: 0, width: w, height: lintel)), with: .color(Theme.Palette.hull))
                    var trim = Path()
                    trim.move(to: CGPoint(x: 0, y: lintel))
                    trim.addLine(to: CGPoint(x: w, y: lintel))
                    context.stroke(trim, with: .color(Theme.Palette.trim), lineWidth: 2)

                    let scallops = 6
                    let width = w / CGFloat(scallops)
                    for index in 0..<scallops {
                        var scallop = Path()
                        let x = CGFloat(index) * width
                        scallop.move(to: CGPoint(x: x, y: lintel))
                        scallop.addLine(to: CGPoint(x: x + width, y: lintel))
                        scallop.addArc(center: CGPoint(x: x + width / 2, y: lintel), radius: width / 2,
                                       startAngle: .degrees(0), endAngle: .degrees(180), clockwise: false)
                        scallop.closeSubpath()
                        context.fill(scallop, with: .color(index.isMultiple(of: 2) ? colour : colour.opacity(0.55)))
                        context.fill(scallop, with: .color(Theme.Palette.roomShadow.opacity(lit ? 0 : 0.4)))
                    }

                    let bulbs = 9
                    let spacing = w / CGFloat(bulbs)
                    let radius = min(lintel * 0.22, spacing * 0.22)
                    for index in 0..<bulbs {
                        let on = lit && (reduceMotion || (index + tick).isMultiple(of: 3) == false)
                        let centre = CGPoint(x: spacing * (CGFloat(index) + 0.5), y: lintel / 2)
                        if on {
                            let glow = CGRect(x: centre.x - radius * 2.5, y: centre.y - radius * 2.5, width: radius * 5, height: radius * 5)
                            context.fill(Path(ellipseIn: glow), with: .radialGradient(
                                Gradient(colors: [Theme.Palette.bulbOn.opacity(0.5), Theme.Palette.bulbOn.opacity(0)]),
                                center: centre, startRadius: 0, endRadius: radius * 2.5))
                        }
                        let bulb = CGRect(x: centre.x - radius, y: centre.y - radius, width: radius * 2, height: radius * 2)
                        context.fill(Path(ellipseIn: bulb), with: .color(on ? Theme.Palette.bulbOn : Theme.Palette.bulbOff))
                    }
                }
            }
        }
    }
}

/// The posts between rooms.
private struct Pillar: View {
    var body: some View {
        LinearGradient(colors: [Theme.Palette.hullShade, Theme.Palette.hull, Theme.Palette.hullShade],
                       startPoint: .leading, endPoint: .trailing)
            .overlay(Rectangle().fill(Theme.Palette.trim.opacity(0.5)).frame(width: 1.5))
    }
}

/// The base of the section, with the room's name on a little plate.
private struct Plinth: View {
    let name: String
    let colour: Color

    var body: some View {
        ZStack {
            Theme.Palette.hull
            Rectangle().fill(Theme.Palette.trim).frame(height: 2).frame(maxHeight: .infinity, alignment: .top)
            Text(name.uppercased())
                .font(Theme.Font.plate)
                .tracking(1.5)
                .foregroundStyle(Theme.Palette.textPrimary.opacity(0.85))
                .lineLimit(1)
                .padding(.horizontal, Theme.Space.m).padding(.vertical, 3)
                .background(Theme.Palette.hullShade, in: Capsule())
                .overlay(Capsule().strokeBorder(colour.opacity(0.7), lineWidth: 1))
        }
    }
}
