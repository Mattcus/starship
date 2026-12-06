import SwiftUI

/// A small moon while calm mode is on, with "End now". Shown on the Bridge.
struct CalmBanner: View {
    let calm: CalmState
    var end: () -> Void = {}

    var body: some View {
        HStack(spacing: Theme.Space.s) {
            Image(systemName: "moon.fill").foregroundStyle(Theme.Palette.calmGlow)
            Text(calm.label).font(Theme.Font.caption).foregroundStyle(Theme.Palette.textPrimary)
            Spacer()
            if calm.canEnd != false {
                Button("End now", action: end).font(Theme.Font.caption).foregroundStyle(Theme.Palette.calmGlow)
            }
        }
        .padding(.horizontal, Theme.Space.m).padding(.vertical, Theme.Space.s)
        .background(Theme.Palette.calm.opacity(0.25), in: Capsule())
        .overlay(Capsule().strokeBorder(Theme.Palette.calm.opacity(0.6), lineWidth: 1))
        .accessibilityElement(children: .combine)
    }
}
