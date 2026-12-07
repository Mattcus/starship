import SwiftUI

extension Theme {
    /// Colours for the crew busts. Option keys match `AvatarPart.options`.
    enum Avatar {
        static let skins: [String: String] = ["s1": "#F7DCCB", "s2": "#EFC3A4", "s3": "#DDA47F", "s4": "#C68A62",
                                              "s5": "#A86D49", "s6": "#8B5636", "s7": "#6A4029", "s8": "#47291A"]
        static let hair: [String: String] = ["black": "#211B18", "brown": "#5B3A22", "auburn": "#93411F", "blonde": "#DDBA62",
                                             "grey": "#9C9CA3", "white": "#ECEAE4", "blue": "#4C7BE0", "pink": "#E2709F",
                                             "green": "#4FB38A", "silver": "#C9CDD6"]
        static let cloth: [String: String] = ["navy": "#2A3858", "teal": "#2F8F8A", "red": "#B9473F", "olive": "#6E7C3D",
                                              "purple": "#6C4FA0", "grey": "#5D6372", "white": "#E6E7EC", "gold": "#D9A441",
                                              "silver": "#AEB4C0"]
        static let backgrounds: [String: String] = ["night": "#283452", "plum": "#3F2C55", "sea": "#1F4F4C", "rust": "#5A3B28",
                                                    "wine": "#522133", "slate": "#30323C", "gold": "#6B5320"]

        static let ink = Color(red: 0.11, green: 0.11, blue: 0.13)
        static let eyeWhite = Color.white
        static let mouth = Color(red: 0.48, green: 0.18, blue: 0.18)
        static let blush = Color(red: 0.94, green: 0.54, blue: 0.54)
        static let trim = Color(red: 0.91, green: 0.71, blue: 0.24)
        static let visor = Color(red: 0.35, green: 0.82, blue: 0.94)
        static let jewel = Color(red: 0.86, green: 0.22, blue: 0.36)
        static let shade = Color.black

        static func colour(_ table: [String: String], _ key: String?) -> Color {
            Color(hex: table[key ?? ""], fallback: Theme.Palette.metal)
        }

        /// The circle behind a bust: the chosen background, or the crew member's own colour.
        static func backdrop(_ look: AvatarSpec, crew: CrewInfo) -> Color {
            swatch(.background, look.background ?? "crew", crewColour: Color(hex: crew.color))
        }

        /// The swatch for a colour option; "crew" (their identity colour) uses the crew colour given.
        static func swatch(_ part: AvatarPart, _ key: String, crewColour: Color) -> Color {
            switch part {
            case .skin: colour(skins, key)
            case .hairColor: colour(hair, key)
            case .collarColor: colour(cloth, key)
            case .background: key == "crew" ? crewColour : colour(backgrounds, key)
            default: Theme.Palette.metal
            }
        }
    }
}
