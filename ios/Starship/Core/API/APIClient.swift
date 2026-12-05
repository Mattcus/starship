import Foundation

nonisolated enum APIError: Error, Equatable, Sendable {
    case unreachable          // no network, or the Mac isn't answering
    case unauthorized         // token missing, wrong or revoked: pair again
    case server(Int, String)  // the server answered with an error
    case badResponse

    var message: String {
        switch self {
        case .unreachable: "Can't reach the ship. Check the address and that Tailscale is on."
        case .unauthorized: "This phone isn't paired, or was revoked."
        case .server(_, let detail): detail
        case .badResponse: "The ship sent something I didn't understand."
        }
    }
}

/// Talks to the Starship server's /api/v2 routes with the device token as a Bearer header.
nonisolated struct APIClient: Sendable {
    let baseURL: URL
    let token: String?
    var session: URLSession = .shared

    static let decoder: JSONDecoder = {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        decoder.dateDecodingStrategy = .custom { decoder in
            let text = try decoder.singleValueContainer().decode(String.self)
            if let date = ServerDate.parse(text) { return date }
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "Not a date: \(text)"))
        }
        return decoder
    }()

    func get<T: Decodable>(_ path: String, as type: T.Type = T.self) async throws -> T {
        try Self.decoder.decode(T.self, from: try await data(path, method: "GET"))
    }

    /// `appending(path:)` would escape a "?", so a query string is split off and added as a query.
    static func url(_ base: URL, _ path: String) -> URL {
        let parts = path.split(separator: "?", maxSplits: 1)
        let url = base.appending(path: String(parts.first ?? ""))
        guard parts.count > 1, var components = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return url }
        components.percentEncodedQuery = String(parts[1])
        return components.url ?? url
    }

    /// The raw body, so screens can cache exactly what the server sent.
    func data(_ path: String, method: String = "GET", body: Encodable? = nil, rawBody: Data? = nil,
              timeout: TimeInterval = 12) async throws -> Data {
        var request = URLRequest(url: Self.url(baseURL, path))
        request.httpMethod = method
        request.timeoutInterval = timeout
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let token { request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            let encoder = JSONEncoder()
            encoder.keyEncodingStrategy = .convertToSnakeCase
            request.httpBody = try encoder.encode(body)
        } else if let rawBody {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = rawBody
        }
        let (data, response): (Data, URLResponse)
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw APIError.unreachable
        }
        guard let http = response as? HTTPURLResponse else { throw APIError.badResponse }
        switch http.statusCode {
        case 200..<300: return data
        case 401: throw APIError.unauthorized
        default:
            let detail = (try? JSONDecoder().decode(ServerError.self, from: data))?.detail ?? "The ship said no (\(http.statusCode))."
            throw APIError.server(http.statusCode, detail)
        }
    }

    // MARK: Routes

    func pair(password: String, deviceName: String) async throws -> PairResponse {
        let body = try await data("api/v2/devices/pair", method: "POST", body: PairBody(password: password, name: deviceName))
        return try Self.decoder.decode(PairResponse.self, from: body)
    }

    func updateRoom(_ key: String, _ change: RoomChange) async throws {
        _ = try await data("api/v2/rooms/\(key)", method: "PATCH", body: change)
    }

    func tickMission(_ id: Int) async throws {
        _ = try await data("api/v2/tasks/\(id)/done", method: "POST")
    }
}

nonisolated struct RoomChange: Codable, Hashable, Sendable {
    var name: String?
    var position: Int?
    var state: RoomState?
}

private nonisolated struct PairBody: Encodable { let password: String; let name: String }
private nonisolated struct ServerError: Decodable { let detail: String }

/// Server times are ISO 8601; older rows may lack an offset, which means UTC.
nonisolated enum ServerDate {
    static func parse(_ text: String) -> Date? {
        let withOffset = text.contains("+") || text.hasSuffix("Z") || text.dropFirst(10).contains("-")
        let full = withOffset ? text : text + "Z"
        let fractional = Date.ISO8601FormatStyle(includingFractionalSeconds: true)
        let plain = Date.ISO8601FormatStyle()
        return (try? fractional.parse(full)) ?? (try? plain.parse(full))
    }
}
