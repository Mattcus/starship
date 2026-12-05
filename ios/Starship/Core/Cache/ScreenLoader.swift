import Foundation
import SwiftData

/// Loads one screen: shows the cached copy straight away, then refreshes from the server.
@Observable
final class ScreenLoader<Value: Decodable & Sendable> {
    let key: String
    let path: String
    private(set) var value: Value?
    private(set) var updatedAt: Date?
    private(set) var isRefreshing = false
    private(set) var errorMessage: String?

    init(key: String, path: String) {
        self.key = key
        self.path = path
    }

    func load(using app: AppModel) async {
        if value == nil, let cached = app.cached(key), let decoded = try? APIClient.decoder.decode(Value.self, from: cached.body) {
            value = decoded
            updatedAt = cached.updatedAt
        }
        await refresh(using: app)
    }

    func refresh(using app: AppModel) async {
        isRefreshing = true
        defer { isRefreshing = false }
        do {
            let body = try await app.fetch(path)
            let decoded = try APIClient.decoder.decode(Value.self, from: body)
            value = decoded
            updatedAt = .now
            errorMessage = nil
            app.store(key, body: body)
        } catch let error as APIError {
            errorMessage = value == nil ? error.message : nil
        } catch {
            errorMessage = value == nil ? APIError.badResponse.message : nil
        }
    }

    /// Change the shown copy locally (an optimistic edit) without waiting for the server.
    func update(_ change: (inout Value) -> Void) {
        guard var current = value else { return }
        change(&current)
        value = current
    }
}
