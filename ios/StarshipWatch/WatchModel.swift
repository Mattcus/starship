import Foundation
import Observation
import WatchConnectivity
import WatchKit

/// The Watch's end of the link: the workout in progress (kept on the Watch across launches) and the next one the
/// phone offers. Every change goes to the phone; a finished workout is handed to the phone, which logs it.
@Observable
final class WatchModel: NSObject {
    private static let key = "watch.activeWorkout"
    private(set) var active: ActiveWorkout?
    private(set) var ready: ActiveWorkout?
    private(set) var phoneSeen = false

    override init() {
        super.init()
        if let data = UserDefaults.standard.data(forKey: Self.key) {
            active = try? JSONDecoder().decode(ActiveWorkout.self, from: data)
        }
    }

    func start() {
        guard WCSession.isSupported() else { return }
        WCSession.default.delegate = self
        WCSession.default.activate()
    }

    // MARK: Changes on the wrist

    func begin() {
        guard var workout = ready else { return }
        workout.startedAt = .now
        workout.updatedAt = .now
        change(workout)
    }

    func tick(exercise: Int, set: Int) {
        guard var workout = active else { return }
        workout.toggle(exercise: exercise, set: set)
        change(workout)
    }

    func nudge(exercise: Int, set: Int, weightUp: Bool) {
        guard var workout = active else { return }
        workout.nudgeWeight(exercise: exercise, set: set, up: weightUp)
        change(workout)
    }

    func skipRest() {
        guard var workout = active else { return }
        workout.restEnds = nil
        workout.updatedAt = .now
        change(workout)
    }

    func finish() {
        guard var workout = active else { return }
        workout.updatedAt = .now
        keep(nil)
        send([WorkoutWire.finish: WorkoutWire.encode(workout)], surely: true)
        WKInterfaceDevice.current().play(.success)
    }

    func stop() {
        guard let workout = active else { return }
        keep(nil)
        send([WorkoutWire.cancel: workout.clientId], surely: true)
    }

    /// The rest is over: a tap on the wrist.
    func restEnded() {
        WKInterfaceDevice.current().play(.notification)
        guard var workout = active else { return }
        workout.restEnds = nil
        active = workout
    }

    private func change(_ workout: ActiveWorkout) {
        keep(workout)
        send([WorkoutWire.active: WorkoutWire.encode(workout)], surely: false)
    }

    private func keep(_ workout: ActiveWorkout?) {
        active = workout
        if let workout, let data = try? JSONEncoder().encode(workout) {
            UserDefaults.standard.set(data, forKey: Self.key)
        } else {
            UserDefaults.standard.removeObject(forKey: Self.key)
        }
    }

    /// Straight away if the phone is reachable; otherwise queued, and delivered when it is.
    private func send(_ message: [String: Any], surely: Bool) {
        guard WCSession.isSupported(), WCSession.default.activationState == .activated else { return }
        let session = WCSession.default
        if session.isReachable {
            session.sendMessage(message, replyHandler: nil) { _ in session.transferUserInfo(message) }
        } else {
            session.transferUserInfo(message)
        }
        _ = surely  // both kinds are queued when the phone is away; finish and stop must never be lost
    }

    // MARK: From the phone

    fileprivate func received(_ context: [String: Any]) {
        phoneSeen = true
        ready = WorkoutWire.decode(context[WorkoutWire.ready])
        let fromPhone = WorkoutWire.decode(context[WorkoutWire.active])
        if let fromPhone {
            if fromPhone.isNewer(than: active) { keep(fromPhone) }
        } else if let mine = active, context[WorkoutWire.active] != nil,
                  let stamp = context[WorkoutWire.stamp] as? Double,
                  Date(timeIntervalSince1970: stamp) > (mine.updatedAt ?? mine.startedAt) {
            keep(nil)  // finished or stopped on the phone after the Watch's last change
        }
    }
}

extension WatchModel: WCSessionDelegate {
    nonisolated func session(_ session: WCSession, activationDidCompleteWith state: WCSessionActivationState, error: Error?) {
        let box = ContextBox(session.receivedApplicationContext)
        Task { @MainActor in if !box.value.isEmpty { self.received(box.value) } }
    }

    nonisolated func session(_ session: WCSession, didReceiveApplicationContext context: [String: Any]) {
        let box = ContextBox(context)
        Task { @MainActor in self.received(box.value) }
    }
}

nonisolated struct ContextBox: @unchecked Sendable {
    let value: [String: Any]
    init(_ value: [String: Any]) { self.value = value }
}
