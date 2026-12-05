import SwiftUI

/// One section of the ship's rotating hull: a slim band above with a line of light in the room's colour,
/// dividers either side, the room seen through its opening, and a plate with the room's icon and name below.
struct BuildingSection: View {
    let room: RoomSummary
    let dayPart: DayPart
    let parallax: CGFloat
    let isFront: Bool
    var zoom: Namespace.ID? = nil

    private var colour: Color { Color(hex: room.theme?.colour) }
    private var lit: Bool { room.state == .on }

    var body: some View {
        GeometryReader { proxy in
            let w = proxy.size.width, h = proxy.size.height
            let band = h * 0.045, base = h * 0.085, divider = w * 0.028
            VStack(spacing: 0) {
                HullBand(colour: colour, lit: lit).frame(height: band)
                HStack(spacing: 0) {
                    Divider().frame(width: divider)
                    RoomInteriorView(room: room, dayPart: dayPart, parallax: parallax, showsData: abs(parallax) < 0.5)
                        .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.window, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: Theme.Radius.window, style: .continuous)
                                .strokeBorder(Theme.Palette.hullShade, lineWidth: 3)
                        )
                        .overlay(
                            RoundedRectangle(cornerRadius: Theme.Radius.window - 3, style: .continuous)
                                .strokeBorder(Theme.Palette.hullEdge, lineWidth: 1)
                                .padding(3)
                        )
                        .overlay(alignment: .topTrailing) { Badge(count: room.glance?.badge ?? 0).padding(Theme.Space.s + 2) }
                        .zoomSource(id: room.key, in: zoom)
                    Divider().frame(width: divider)
                }
                .background(Theme.Palette.hull)
                Nameplate(room: room, colour: colour).frame(height: base)
            }
            .frame(width: w, height: h)
        }
        .shadow(color: Theme.Palette.roomShadow.opacity(isFront ? 0.5 : 0.25), radius: isFront ? 22 : 8, y: 10)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityText)
    }

    private var accessibilityText: String {
        let facts = (room.glance?.highlights ?? []).map { "\($0.label): \($0.value)" }
        return ([room.name, room.glance?.line ?? ""] + facts).filter { !$0.isEmpty }.joined(separator: ". ")
    }
}

/// The hull above each room: brushed dark metal with one fine line of light in the room's colour.
private struct HullBand: View {
    let colour: Color
    let lit: Bool

    var body: some View {
        ZStack(alignment: .bottom) {
            LinearGradient(colors: [Theme.Palette.hull, Theme.Palette.hullShade], startPoint: .top, endPoint: .bottom)
            Rectangle().fill(Theme.Palette.hullEdge).frame(height: 1).frame(maxHeight: .infinity, alignment: .top)
            Capsule()
                .fill(colour.opacity(lit ? 0.95 : 0.3))
                .frame(height: 2)
                .padding(.horizontal, Theme.Space.l)
                .padding(.bottom, Theme.Space.xs)
                .shadow(color: colour.opacity(lit ? 0.9 : 0), radius: 4)
        }
    }
}

/// The slim frame between neighbouring rooms.
private struct Divider: View {
    var body: some View {
        LinearGradient(colors: [Theme.Palette.hullShade, Theme.Palette.hull, Theme.Palette.hullShade],
                       startPoint: .leading, endPoint: .trailing)
            .overlay(Rectangle().fill(Theme.Palette.hullEdge).frame(width: 1))
    }
}

/// Below each room: its icon and name on a plate.
private struct Nameplate: View {
    let room: RoomSummary
    let colour: Color

    var body: some View {
        ZStack {
            LinearGradient(colors: [Theme.Palette.hull, Theme.Palette.hullShade], startPoint: .top, endPoint: .bottom)
            Rectangle().fill(Theme.Palette.hullEdge).frame(height: 1).frame(maxHeight: .infinity, alignment: .top)
            HStack(spacing: Theme.Space.s) {
                Image(systemName: RoomArt.symbol(for: room.key))
                    .font(.system(size: 13, weight: .bold))
                    .foregroundStyle(colour)
                Text(room.name.uppercased())
                    .font(Theme.Font.plate)
                    .tracking(1.6)
                    .foregroundStyle(Theme.Palette.textPrimary.opacity(0.9))
                    .lineLimit(1)
            }
            .padding(.horizontal, Theme.Space.m).padding(.vertical, Theme.Space.xs + 1)
            .background(Theme.Palette.hullShade, in: Capsule())
            .overlay(Capsule().strokeBorder(Theme.Palette.hullEdge, lineWidth: 1))
        }
    }
}

private extension View {
    /// Where the zoom into a room starts from, when the carousel gives us a namespace.
    @ViewBuilder func zoomSource(id: String, in namespace: Namespace.ID?) -> some View {
        if let namespace {
            matchedTransitionSource(id: id, in: namespace) { $0.clipShape(RoundedRectangle(cornerRadius: Theme.Radius.window, style: .continuous)) }
        } else {
            self
        }
    }
}
