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
}
