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
        // The simulator never asks for Face ID (its Face ID is awkward to drive), and
        // UI tests can skip it with -skipLock. A real iPhone always asks.
        #if targetEnvironment(simulator)
        let requireUnlock = false
        #else
        let requireUnlock = !ProcessInfo.processInfo.arguments.contains("-skipLock")
        #endif
        _app = State(initialValue: AppModel(container: container, requireUnlock: requireUnlock))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(app)
                .modelContainer(container)
                .preferredColorScheme(.dark)
                .task { WatchLink.shared.start(app: app) }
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
