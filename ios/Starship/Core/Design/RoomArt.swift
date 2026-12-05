import SwiftUI

/// Each room's icon, shown on its name plate and in lists.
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

    /// Every room, in the ship's usual order, for "move to room" menus. Names can be changed in the room itself.
    static let keys = ["bridge", "navigation", "studio", "comms", "shuttle", "vault", "gym", "kitchen", "wardrobe",
                       "quarters", "rec", "observatory", "library"]

    static func name(for key: String) -> String {
        key == "rec" ? "Rec Room" : key.prefix(1).uppercased() + key.dropFirst()
    }
}
