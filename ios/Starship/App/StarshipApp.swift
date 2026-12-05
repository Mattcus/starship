import SwiftData
import SwiftUI

@main
struct StarshipApp: App {
    private let container: ModelContainer
    @State private var app: AppModel
    @Environment(\.scenePhase) private var scenePhase

    init() {
        let container = try! ModelContainer(for: CachedScreen.self, PendingWrite.self)
        self.container = container
        // UI tests and screenshots can skip Face ID with -skipLock.
        _app = State(initialValue: AppModel(container: container, requireUnlock: !ProcessInfo.processInfo.arguments.contains("-skipLock")))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(app)
                .modelContainer(container)
                .preferredColorScheme(.dark)
        }
        .onChange(of: scenePhase) { _, phase in app.scenePhaseChanged(phase) }
    }
}

struct RootView: View {
    @Environment(AppModel.self) private var app

    var body: some View {
        ZStack {
            Theme.Palette.background.ignoresSafeArea()
            switch app.phase {
            case .pairing: PairingView()
            case .locked: LockView()
            case .ready: CarouselView()
            }
        }
        .animation(.smooth, value: app.phase)
    }
}
