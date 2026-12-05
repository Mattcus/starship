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

        // The carousel building: its hull, trim and marquee bulbs.
        static let hull = Color(red: 0.14, green: 0.15, blue: 0.22)
        static let hullShade = Color(red: 0.08, green: 0.09, blue: 0.14)
        static let trim = Color(red: 0.96, green: 0.72, blue: 0.24)
        static let bulbOn = Color(red: 1.0, green: 0.88, blue: 0.55)
        static let bulbOff = Color(red: 0.45, green: 0.38, blue: 0.25)
        static let roomShadow = Color.black
        static let holo = Color(red: 0.07, green: 0.08, blue: 0.13).opacity(0.78)
        static let holoEdge = Color.white.opacity(0.28)
        static let lamp = Color(red: 1.0, green: 0.92, blue: 0.70)

        /// The sky through each room's back window, by time of day.
        enum Sky {
            static let morning = [Color(red: 0.98, green: 0.66, blue: 0.48), Color(red: 0.55, green: 0.70, blue: 0.95)]
            static let day = [Color(red: 0.42, green: 0.68, blue: 0.98), Color(red: 0.72, green: 0.86, blue: 1.0)]
            static let evening = [Color(red: 0.36, green: 0.24, blue: 0.55), Color(red: 0.98, green: 0.52, blue: 0.40)]
            static let night = [Color(red: 0.03, green: 0.04, blue: 0.12), Color(red: 0.12, green: 0.14, blue: 0.32)]
            static let sun = Color(red: 1.0, green: 0.90, blue: 0.60)
            static let star = Color.white.opacity(0.85)
        }
    }

    enum Font {
        static let hero = SwiftUI.Font.system(size: 40, weight: .heavy, design: .rounded)
        static let title = SwiftUI.Font.system(size: 28, weight: .bold, design: .rounded)
        static let heading = SwiftUI.Font.system(size: 20, weight: .bold, design: .rounded)
        static let body = SwiftUI.Font.system(size: 17, weight: .regular, design: .rounded)
        static let bodyStrong = SwiftUI.Font.system(size: 17, weight: .semibold, design: .rounded)
        static let caption = SwiftUI.Font.system(size: 13, weight: .medium, design: .rounded)
        static let badge = SwiftUI.Font.system(size: 13, weight: .heavy, design: .rounded)
        static let date = SwiftUI.Font.system(size: 30, weight: .heavy, design: .rounded)
        static let holoLabel = SwiftUI.Font.system(size: 10, weight: .bold, design: .rounded)
        static let holoValue = SwiftUI.Font.system(size: 14, weight: .semibold, design: .rounded)
        static let plate = SwiftUI.Font.system(size: 11, weight: .heavy, design: .rounded)
    }

    enum Space {
        static let xs: CGFloat = 4
        static let s: CGFloat = 8
        static let m: CGFloat = 16
        static let l: CGFloat = 24
        static let xl: CGFloat = 40
    }

    enum Radius {
        static let card: CGFloat = 22
        static let chip: CGFloat = 12
        static let diorama: CGFloat = 36
        static let window: CGFloat = 18
        static let holo: CGFloat = 12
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
