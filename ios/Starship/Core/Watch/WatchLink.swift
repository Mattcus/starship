import Foundation
import WatchConnectivity

/// The phone's end of the link to the Watch app (Phase 4, slice H). The phone sends the workout in progress and the
/// next one from the plan; the Watch sends back ticks, and a finished workout, which the phone logs through the usual
/// offline queue. If there's no Watch, all of this quietly does nothing.
final class WatchLink: NSObject {
    static let shared = WatchLink()
    weak var app: AppModel?

    func start(app: AppModel) {
        self.app = app
        guard WCSession.isSupported() else { return }
        WCSession.default.delegate = self
        WCSession.default.activate()
    }

    func send(active: ActiveWorkout?, ready: ActiveWorkout?) {
        guard WCSession.isSupported(), WCSession.default.activationState == .activated else { return }
        let context: [String: Any] = [WorkoutWire.active: WorkoutWire.encode(active), WorkoutWire.ready: WorkoutWire.encode(ready),
                                      WorkoutWire.stamp: Date.now.timeIntervalSince1970]
        try? WCSession.default.updateApplicationContext(context)
    }

    fileprivate func handle(_ message: [String: Any]) {
        if let done = WorkoutWire.decode(message[WorkoutWire.finish]) {
            WorkoutStore.shared.received(nil, clearing: done.clientId)
            Task { await app?.logWorkout(done, finishedAt: done.updatedAt ?? .now) }
        } else if let clientId = message[WorkoutWire.cancel] as? String {
            WorkoutStore.shared.received(nil, clearing: clientId)
        } else if let workout = WorkoutWire.decode(message[WorkoutWire.active]) {
            WorkoutStore.shared.received(workout)
        }
    }
}

extension WatchLink: WCSessionDelegate {
    nonisolated func session(_ session: WCSession, activationDidCompleteWith state: WCSessionActivationState, error: Error?) {
        Task { @MainActor in
            WatchLink.shared.send(active: WorkoutStore.shared.active, ready: WorkoutStore.shared.ready)
        }
    }

    nonisolated func sessionDidBecomeInactive(_ session: WCSession) {}

    nonisolated func sessionDidDeactivate(_ session: WCSession) {
        session.activate()  // a new Watch was paired
    }

    nonisolated func session(_ session: WCSession, didReceiveMessage message: [String: Any]) {
        let box = MessageBox(message)
        Task { @MainActor in WatchLink.shared.handle(box.value) }
    }

    nonisolated func session(_ session: WCSession, didReceiveUserInfo userInfo: [String: Any] = [:]) {
        let box = MessageBox(userInfo)
        Task { @MainActor in WatchLink.shared.handle(box.value) }
    }
}

/// WatchConnectivity hands over plain property-list dictionaries; this carries one across to the main actor.
nonisolated struct MessageBox: @unchecked Sendable {
    let value: [String: Any]
    init(_ value: [String: Any]) { self.value = value }
}
