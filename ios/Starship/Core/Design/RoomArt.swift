import SwiftUI

/// Placeholder art for each room (decision D10): the centrepiece and props drawn inside each room's window.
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
