import SwiftUI

/// The Starship Watch app (Phase 4, slice H): the workout on the wrist. Tick a set with a tap, rest with a timer,
/// and a wrist tap when it's time to go again. It keeps in step with the phone, which logs the workout.
@main
struct StarshipWatchApp: App {
    @State private var model = WatchModel()

    var body: some Scene {
        WindowGroup {
            WatchHomeView()
                .environment(model)
                .task { model.start() }
        }
    }
}
