import Foundation
import SwiftData

/// The last response for one screen, exactly as the server sent it (decision D7: render from cache first).
@Model
final class CachedScreen {
    @Attribute(.unique) var key: String
    var body: Data
    var updatedAt: Date

    init(key: String, body: Data, updatedAt: Date = .now) {
        self.key = key
        self.body = body
        self.updatedAt = updatedAt
    }
}

/// A change made on the phone that hasn't reached the server yet. Sent in order when the ship is reachable.
@Model
final class PendingWrite {
    var createdAt: Date
    var method: String
    var path: String
    var body: Data?
    /// For a ticked mission: lets screens show it as done before it syncs.
    var missionId: Int?

    init(method: String, path: String, body: Data? = nil, missionId: Int? = nil, createdAt: Date = .now) {
        self.method = method
        self.path = path
        self.body = body
        self.missionId = missionId
        self.createdAt = createdAt
    }
}
