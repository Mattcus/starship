import SwiftUI

/// First launch: the server address (prefilled) and the app password, swapped for a device token.
struct PairingView: View {
    @Environment(AppModel.self) private var app
    @State private var server = ""
    @State private var password = ""
    @State private var isPairing = false
    @State private var errorMessage: String?
    @FocusState private var passwordFocused: Bool

    var body: some View {
        // Scrolls at the largest text sizes so nothing is cut off (D44).
        GeometryReader { proxy in
            ScrollView {
                form.frame(minHeight: proxy.size.height)
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .onAppear { if server.isEmpty { server = app.serverAddress } }
    }

    private var form: some View {
        VStack(alignment: .leading, spacing: Theme.Space.l) {
            Spacer()
            Image(systemName: "sparkles").font(.system(size: 44)).foregroundStyle(Theme.Palette.accent)
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                Text("Welcome aboard, Captain").font(Theme.Font.title).fixedSize(horizontal: false, vertical: true)
                Text("Pair this iPhone with the ship once. After that, Face ID opens it.")
                    .font(Theme.Font.body).foregroundStyle(Theme.Palette.textSecondary).fixedSize(horizontal: false, vertical: true)
            }
            VStack(spacing: Theme.Space.m) {
                field("Server address", text: $server, systemImage: "server.rack")
                    .keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
                HStack {
                    Image(systemName: "key.fill").foregroundStyle(Theme.Palette.textFaint).frame(minWidth: 24)
                    SecureField("App password", text: $password)
                        .focused($passwordFocused)
                        .submitLabel(.go)
                        .onSubmit(pair)
                }
                .padding(Theme.Space.m)
                .background(Theme.Palette.surface, in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
            }
            if let errorMessage {
                Text(errorMessage).font(Theme.Font.caption).foregroundStyle(Theme.Palette.warning)
            }
            Button(action: pair) {
                HStack {
                    if isPairing { ProgressView().tint(Theme.Palette.background) }
                    Text(isPairing ? "Pairing…" : "Pair this iPhone").font(Theme.Font.bodyStrong).multilineTextAlignment(.center)
                }
                .frame(maxWidth: .infinity).padding(.vertical, Theme.Space.m)
            }
            .buttonStyle(.borderedProminent)
            .buttonBorderShape(.capsule)
            .tint(Theme.Palette.accent)
            .foregroundStyle(Theme.Palette.background)
            .disabled(isPairing || server.isEmpty)
            Spacer()
        }
        .padding(Theme.Space.l)
        .foregroundStyle(Theme.Palette.textPrimary)
    }

    private func field(_ title: String, text: Binding<String>, systemImage: String) -> some View {
        HStack {
            Image(systemName: systemImage).foregroundStyle(Theme.Palette.textFaint).frame(minWidth: 24)
            TextField(title, text: text)
        }
        .padding(Theme.Space.m)
        .background(Theme.Palette.surface, in: RoundedRectangle(cornerRadius: Theme.Radius.chip, style: .continuous))
    }

    private func pair() {
        guard !isPairing else { return }
        isPairing = true
        errorMessage = nil
        Task {
            defer { isPairing = false }
            do {
                try await app.pair(server: server, password: password)
            } catch let error as APIError {
                errorMessage = error == .unauthorized ? "That password didn't work." : error.message
            } catch {
                errorMessage = APIError.badResponse.message
            }
        }
    }
}
