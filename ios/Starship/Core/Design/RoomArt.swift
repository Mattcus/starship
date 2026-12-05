import SwiftUI

/// Placeholder diorama art for each room (decision D10): flat shapes in 3–4 parallax layers.
enum RoomArt {
    static func symbol(for key: String) -> String {
        switch key {
        case "bridge": "steeringwheel"
        case "navigation": "map.fill"
        case "studio": "paintpalette.fill"
        case "comms": "megaphone.fill"
        case "shuttle": "airplane.departure"
        case "vault": "banknote.fill"
        case "gym": "dumbbell.fill"
        case "kitchen": "fork.knife"
        case "wardrobe": "tshirt.fill"
        case "quarters": "house.fill"
        case "rec": "gamecontroller.fill"
        case "observatory": "moon.stars.fill"
        case "library": "books.vertical.fill"
        default: "square.dashed"
        }
    }

    /// Smaller props scattered in the middle layer.
    static func props(for key: String) -> [String] {
        switch key {
        case "bridge": ["star.fill", "circle.grid.cross.fill"]
        case "navigation": ["calendar", "location.north.fill"]
        case "studio": ["music.note", "pencil.and.scribble"]
        case "comms": ["bubble.left.fill", "antenna.radiowaves.left.and.right"]
        case "shuttle": ["briefcase.fill", "paperplane.fill"]
        case "vault": ["dollarsign.circle.fill", "chart.line.uptrend.xyaxis"]
        case "gym": ["figure.run", "heart.fill"]
        case "kitchen": ["carrot.fill", "cup.and.saucer.fill"]
        case "wardrobe": ["hanger", "eyeglasses"]
        case "quarters": ["bed.double.fill", "figure.and.child.holdinghands"]
        case "rec": ["tv.fill", "book.fill"]
        case "observatory": ["sparkles", "leaf.fill"]
        case "library": ["graduationcap.fill", "lightbulb.fill"]
        default: ["circle.fill", "square.fill"]
        }
    }
}

/// A little cutaway room. `parallax` runs -1…1 as the room swings past the front, sliding each layer by its depth.
struct DioramaView: View {
    let room: RoomSummary
    var parallax: CGFloat = 0

    private var colour: Color { Color(hex: room.theme?.colour) }

    var body: some View {
        GeometryReader { proxy in
            let width = proxy.size.width
            ZStack {
                // Layer 1: back wall, on a solid base so rooms behind never show through
                Theme.Palette.surface
                LinearGradient(colors: [colour.opacity(0.55), colour.opacity(0.18)], startPoint: .top, endPoint: .bottom)
                Circle().fill(colour.opacity(0.35)).frame(width: width * 0.9).offset(x: parallax * width * 0.04, y: -width * 0.35)
                // Layer 2: floor
                Ellipse().fill(Theme.Palette.background.opacity(0.55))
                    .frame(width: width * 1.3, height: width * 0.5)
                    .offset(x: parallax * width * 0.08, y: width * 0.45)
                // Layer 3: props
                HStack(spacing: width * 0.28) {
                    ForEach(RoomArt.props(for: room.key), id: \.self) { prop in
                        Image(systemName: prop).font(.system(size: width * 0.12)).foregroundStyle(.white.opacity(0.55))
                    }
                }
                .offset(x: parallax * width * 0.16, y: width * 0.12)
                // Layer 4: the room's centrepiece and its crew member
                Image(systemName: RoomArt.symbol(for: room.key))
                    .font(.system(size: width * 0.28, weight: .bold))
                    .foregroundStyle(.white)
                    .shadow(color: colour.opacity(0.8), radius: 18)
                    .offset(x: parallax * width * 0.26, y: -width * 0.06)
                CrewBubble(crew: room.crew, size: width * 0.17)
                    .offset(x: width * 0.3 + parallax * width * 0.3, y: width * 0.3)
            }
            .frame(width: proxy.size.width, height: proxy.size.height)
        }
        .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.diorama, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.diorama, style: .continuous).strokeBorder(colour.opacity(0.6), lineWidth: 2))
    }
}
