import SwiftUI

/// Face ID on every open, and after five minutes in the background.
struct LockView: View {
    @Environment(AppModel.self) private var app

    var body: some View {
        VStack(spacing: Theme.Space.l) {
            Image(systemName: "faceid").font(.system(size: 64)).foregroundStyle(Theme.Palette.accent)
            Text("Starship is locked").font(Theme.Font.heading).foregroundStyle(Theme.Palette.textPrimary)
            Button("Unlock") { Task { await app.unlock() } }
                .font(Theme.Font.bodyStrong)
                .buttonStyle(.bordered)
                .buttonBorderShape(.capsule)
                .tint(Theme.Palette.accent)
        }
        .task { await app.unlock() }
    }
}
