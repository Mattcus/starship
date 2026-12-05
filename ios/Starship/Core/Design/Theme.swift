import SwiftUI

/// Design tokens. Views use these, never raw colours or sizes (CLAUDE.md: Swift conventions).
enum Theme {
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
    }

    enum Font {
        static let hero = SwiftUI.Font.system(size: 40, weight: .heavy, design: .rounded)
        static let title = SwiftUI.Font.system(size: 28, weight: .bold, design: .rounded)
        static let heading = SwiftUI.Font.system(size: 20, weight: .bold, design: .rounded)
        static let body = SwiftUI.Font.system(size: 17, weight: .regular, design: .rounded)
        static let bodyStrong = SwiftUI.Font.system(size: 17, weight: .semibold, design: .rounded)
        static let caption = SwiftUI.Font.system(size: 13, weight: .medium, design: .rounded)
        static let badge = SwiftUI.Font.system(size: 13, weight: .heavy, design: .rounded)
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
