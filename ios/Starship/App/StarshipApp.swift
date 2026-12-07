import SwiftData
import SwiftUI

@main
struct StarshipApp: App {
    private let container: ModelContainer
    @State private var app: AppModel
    @Environment(\.scenePhase) private var scenePhase

    init() {
        let container = Self.openCache()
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

    /// The offline cache. If it can't be opened (say a future change can't migrate it), the old file is moved aside,
    /// not deleted, and a fresh cache starts, so the app never crashes on launch; screens refill from the ship.
    static func openCache() -> ModelContainer {
        let types: [any PersistentModel.Type] = [CachedScreen.self, PendingWrite.self]
        let store = URL.applicationSupportDirectory.appending(path: "default.store")
        if let container = try? ModelContainer(for: Schema(types), configurations: ModelConfiguration(url: store)) { return container }
        let stamp = Int(Date().timeIntervalSince1970)
        for suffix in ["", "-shm", "-wal"] {
            let file = URL(filePath: store.path(percentEncoded: false) + suffix)
            try? FileManager.default.moveItem(at: file, to: URL(filePath: store.path(percentEncoded: false) + ".unreadable-\(stamp)" + suffix))
        }
        if let container = try? ModelContainer(for: Schema(types), configurations: ModelConfiguration(url: store)) { return container }
        // Last resort: keep running from memory for this launch.
        return try! ModelContainer(for: Schema(types), configurations: ModelConfiguration(isStoredInMemoryOnly: true))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(app)
                .modelContainer(container)
                .preferredColorScheme(.dark)
                // Text grows with the phone's setting up to about twice the standard size (D44).
                // The very largest sizes break the side-by-side rows, so they stop here.
                .dynamicTypeSize(...DynamicTypeSize.accessibility2)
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
