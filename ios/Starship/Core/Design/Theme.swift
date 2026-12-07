import SwiftUI

/// Design tokens. Views use these, never raw colours or sizes (CLAUDE.md: Swift conventions).
nonisolated enum Theme {
    enum Palette {
        static let background = Color(red: 0.05, green: 0.06, blue: 0.10)
        static let surface = Color(red: 0.11, green: 0.12, blue: 0.18)
        static let surfaceRaised = Color(red: 0.16, green: 0.17, blue: 0.25)
        static let textPrimary = Color.white
        static let textSecondary = Color.white.opacity(0.68)
        static let textFaint = Color.white.opacity(0.42)
        static let accent = Color(red: 0.96, green: 0.72, blue: 0.24)
        static let success = Color(red: 0.36, green: 0.86, blue: 0.56)
        static let warning = Color(red: 0.98, green: 0.62, blue: 0.27)
        static let badge = Color(red: 0.98, green: 0.33, blue: 0.40)
        static let emptySeat = Color.white.opacity(0.18)

        // The ship: the hull round the rooms, and the materials inside them.
        static let hull = Color(red: 0.14, green: 0.15, blue: 0.20)
        static let hullShade = Color(red: 0.07, green: 0.08, blue: 0.11)
        static let hullEdge = Color.white.opacity(0.14)
        static let roomShadow = Color.black
        static let wall = Color(red: 0.15, green: 0.16, blue: 0.21)
        static let wallShade = Color(red: 0.09, green: 0.10, blue: 0.14)
        static let ceiling = Color(red: 0.06, green: 0.07, blue: 0.10)
        static let floor = Color(red: 0.11, green: 0.12, blue: 0.16)
        static let seam = Color.black.opacity(0.35)
        static let seamLight = Color.white.opacity(0.06)
        static let furniture = Color(red: 0.24, green: 0.25, blue: 0.32)
        static let furnitureTop = Color(red: 0.36, green: 0.38, blue: 0.46)
        static let furnitureShade = Color(red: 0.16, green: 0.17, blue: 0.22)
        static let fabric = Color(red: 0.30, green: 0.31, blue: 0.39)
        static let metal = Color(red: 0.55, green: 0.58, blue: 0.66)
        static let display = Color(red: 0.04, green: 0.05, blue: 0.09).opacity(0.86)
        static let displayEdge = Color.white.opacity(0.16)
        static let track = Color.white.opacity(0.12)
        static let leaf = Color(red: 0.36, green: 0.72, blue: 0.48)
        // Phase 5 slice I: trophy tiers, and the decorations' own colours
        static let gold = Color(red: 0.96, green: 0.76, blue: 0.26)
        static let silver = Color(red: 0.78, green: 0.81, blue: 0.86)
        static let bronze = Color(red: 0.80, green: 0.52, blue: 0.30)
        static let water = Color(red: 0.25, green: 0.62, blue: 0.86)
        static let fish = Color(red: 0.98, green: 0.55, blue: 0.24)
        /// The Observatory's calm violet: calm mode, check-ins and the breathing circle.
        static let calm = Color(red: 0.49, green: 0.36, blue: 0.96)
        static let calmGlow = Color(red: 0.70, green: 0.62, blue: 1.00)
        // The week's load (Observatory): calm colours, never red.
        static let loadLight = Color(red: 0.36, green: 0.86, blue: 0.56).opacity(0.75)
        static let loadNormal = Color(red: 0.45, green: 0.66, blue: 0.98).opacity(0.85)
        static let loadHeavy = Color(red: 0.98, green: 0.62, blue: 0.27)
        // The Kitchen (Phase 4, slice D): calm food colours, never red
        static let kitchen = Color(red: 0.55, green: 0.84, blue: 0.29)
        static let protein = Color(red: 0.45, green: 0.66, blue: 0.98)
        static let carbs = Color(red: 0.96, green: 0.72, blue: 0.24)
        static let fat = Color(red: 0.80, green: 0.55, blue: 0.95)
        // The Gym (Phase 4, slice F)
        static let gym = Color(red: 0.96, green: 0.45, blue: 0.24)

        static func tier(_ tier: String) -> Color {
            switch tier {
            case "gold": gold
            case "silver": silver
            default: bronze
            }
        }
        // Tracks: the day job, creative work and the rest of life
        static let trackDayJob = Color(red: 0.45, green: 0.66, blue: 0.98)
        static let trackCreative = Color(red: 0.96, green: 0.72, blue: 0.24)
        static let trackLife = Color(red: 0.36, green: 0.86, blue: 0.56)
    }

    /// The Wardrobe's clothing colours (the server's fixed list), drawn as small swatches.
    enum Clothing {
        static let swatches: [String: Color] = [
            "black": Color(red: 0.08, green: 0.08, blue: 0.09), "white": Color(red: 0.96, green: 0.96, blue: 0.95),
            "grey": Color(red: 0.55, green: 0.56, blue: 0.58), "navy": Color(red: 0.12, green: 0.17, blue: 0.36),
            "blue": Color(red: 0.25, green: 0.47, blue: 0.85), "denim": Color(red: 0.30, green: 0.42, blue: 0.60),
            "green": Color(red: 0.22, green: 0.58, blue: 0.33), "olive": Color(red: 0.42, green: 0.45, blue: 0.22),
            "brown": Color(red: 0.42, green: 0.27, blue: 0.16), "tan": Color(red: 0.76, green: 0.60, blue: 0.42),
            "beige": Color(red: 0.88, green: 0.81, blue: 0.68), "cream": Color(red: 0.97, green: 0.94, blue: 0.84),
            "red": Color(red: 0.82, green: 0.18, blue: 0.20), "burgundy": Color(red: 0.47, green: 0.10, blue: 0.18),
            "pink": Color(red: 0.95, green: 0.60, blue: 0.70), "purple": Color(red: 0.48, green: 0.28, blue: 0.66),
            "yellow": Color(red: 0.96, green: 0.83, blue: 0.25), "orange": Color(red: 0.95, green: 0.52, blue: 0.18),
        ]
        static let pattern = LinearGradient(colors: [Color(red: 0.82, green: 0.18, blue: 0.20), Color(red: 0.96, green: 0.83, blue: 0.25),
                                                     Color(red: 0.25, green: 0.47, blue: 0.85)], startPoint: .topLeading, endPoint: .bottomTrailing)
        static let swatchEdge = Color.white.opacity(0.35)
        /// The dressmaker's mannequin the outfit figure is drawn on: smooth, pale, no face.
        static let mannequin = Color(red: 0.80, green: 0.80, blue: 0.82)
        static let mannequinShine = Color.white.opacity(0.35)
    }

    /// Reading text follows the phone's text size (catch-up E, D44): the same sizes as before at the
    /// standard setting, larger when Marcus turns it up. The hero, date and the dioramas' display
    /// fonts stay fixed: they're drawn into the art, which has room for one size only.
    enum Font {
        static let hero = SwiftUI.Font.system(size: 40, weight: .heavy, design: .rounded)
        static let title = SwiftUI.Font.system(.title, design: .rounded, weight: .bold)
        static let heading = SwiftUI.Font.system(.title3, design: .rounded, weight: .bold)
        static let body = SwiftUI.Font.system(.body, design: .rounded)
        static let bodyStrong = SwiftUI.Font.system(.body, design: .rounded, weight: .semibold)
        static let caption = SwiftUI.Font.system(.footnote, design: .rounded, weight: .medium)
        static let badge = SwiftUI.Font.system(.footnote, design: .rounded, weight: .heavy)
        static let date = SwiftUI.Font.system(size: 30, weight: .heavy, design: .rounded)
        static let displayStrong = SwiftUI.Font.system(size: 17, weight: .semibold, design: .rounded)
        static let displayLabel = SwiftUI.Font.system(size: 9, weight: .bold, design: .rounded)
        static let displayValue = SwiftUI.Font.system(size: 13, weight: .semibold, design: .rounded)
        static let displayBig = SwiftUI.Font.system(size: 24, weight: .heavy, design: .rounded)
        static let gauge = SwiftUI.Font.system(size: 12, weight: .heavy, design: .rounded)
        static let plate = SwiftUI.Font.system(size: 12, weight: .heavy, design: .rounded)
    }

    enum Space {
        static let xs: CGFloat = 4
        static let s: CGFloat = 8
        static let m: CGFloat = 16
        static let l: CGFloat = 24
        static let xl: CGFloat = 40
    }

    /// Movement that follows the phone's Reduce Motion setting (catch-up E, D44).
    enum Motion {
        /// The carousel turning to a room: a spring, or an instant snap with Reduce Motion.
        static func turn(reduced: Bool) -> Animation? {
            reduced ? nil : .spring(response: 0.55, dampingFraction: 0.8)
        }
        /// A celebration appearing: a bouncy pop, or a plain fade with Reduce Motion.
        static func celebrate(reduced: Bool) -> Animation {
            reduced ? .easeOut(duration: 0.3) : .spring(duration: 0.5, bounce: 0.4)
        }
        /// Where a swipe on the carousel lands. Normally the flick carries it (momentum); with Reduce
        /// Motion the drum doesn't follow the finger and a swipe moves exactly one room.
        static func landing(from start: Double, translation: CGFloat, predicted: CGFloat, step: CGFloat, reduced: Bool) -> Double {
            guard step > 0 else { return start.rounded() }
            if reduced {
                guard abs(translation) >= step * 0.15 else { return start.rounded() }
                return start.rounded() + (translation < 0 ? 1 : -1)
            }
            return (start - Double(predicted / step)).rounded()
        }
    }

    enum Radius {
        static let card: CGFloat = 22
        static let chip: CGFloat = 12
        static let diorama: CGFloat = 36
        static let window: CGFloat = 22
        static let display: CGFloat = 10
    }
}

extension Color {
    /// A colour sent by the server as #RRGGBB (room themes, crew colours). Falls back to the accent.
    init(hex: String?, fallback: Color = Theme.Palette.accent) {
        guard let hex, hex.hasPrefix("#"), hex.count == 7, let value = UInt32(hex.dropFirst(), radix: 16) else {
            self = fallback
            return
        }
        self.init(red: Double((value >> 16) & 0xFF) / 255, green: Double((value >> 8) & 0xFF) / 255, blue: Double(value & 0xFF) / 255)
    }
}
