import Foundation

/// The Comms room from `GET /api/v2/comms`: channels, the ideas inbox, the content calendar,
/// visibility excursions and any content session on offer. One request; renders from cache.
nonisolated struct CommsScreen: Codable, Hashable, Sendable {
    var today: String
    var officer: CrewInfo?
    var channels: [CommsChannel]
    var removed: [RemovedChannel]
    var ideas: [ContentPost]
    var calendar: [ContentPost]
    var excursions: [Excursion]
    var contentDay: ContentDay?
}

nonisolated struct CommsChannel: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
    var kind: String
    var side: String
    var link: String
    var cadence: String
    var cadenceLabel: String
    var status: String
    var position: Int
    var postedThisWeek: Int
    var plannedThisWeek: Int
    var perWeek: Int?
    var lastPostedOn: String?
}

nonisolated struct RemovedChannel: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
}

nonisolated struct ContentPost: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var notes: String
    var caption: String
    var status: String
    var side: String
    var channelId: Int?
    var channel: String?
    var channelKind: String?
    var groupId: Int?
    var alsoOn: [String]
    var plannedOn: String?
    var postedOn: String?
    var postUrl: String
    var origin: String
}

nonisolated struct Excursion: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var kind: String
    var date: String?
    var reason: String
    var who: String
    var topic: String
    var stage: String
}

nonisolated struct ContentDay: Codable, Hashable, Sendable {
    let id: Int
    var title: String
    var startAt: Date
    var endAt: Date
    var reason: String
}

// MARK: Writes (all queued, so they work offline)

nonisolated struct NewChannel: Codable, Hashable, Sendable {
    var name = ""
    var kind = "social"
    var side = "personal"
    var link = ""
    var cadence = ""
    var clientId = UUID().uuidString
}

/// A change to a channel. Only what's set is sent.
nonisolated struct ChannelEdit: Encodable, Sendable {
    var name: String?
    var kind: String?
    var side: String?
    var link: String?
    var cadence: String?
    var status: String?
}

nonisolated struct NewIdea: Codable, Hashable, Sendable {
    var title = ""
    var notes = ""
    var side = "personal"
    var origin = "typed"
    var clientId = UUID().uuidString
}

nonisolated struct PlanRequest: Encodable, Sendable {
    var channelIds: [Int]
    var plannedOn: String?
}

/// A change to a post. Only what's set is sent; `clearDate` sends an explicit null to take the date off.
nonisolated struct PostEdit: Encodable, Sendable {
    var title: String?
    var notes: String?
    var caption: String?
    var status: String?
    var plannedOn: String?
    var clearDate = false
    var postUrl: String?

    enum CodingKeys: String, CodingKey { case title, notes, caption, status, plannedOn, postUrl }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        try box.encodeIfPresent(title, forKey: .title)
        try box.encodeIfPresent(notes, forKey: .notes)
        try box.encodeIfPresent(caption, forKey: .caption)
        try box.encodeIfPresent(status, forKey: .status)
        try box.encodeIfPresent(postUrl, forKey: .postUrl)
        if clearDate { try box.encodeNil(forKey: .plannedOn) } else { try box.encodeIfPresent(plannedOn, forKey: .plannedOn) }
    }
}

// MARK: Words and symbols

enum Comms {
    static let statuses = ["idea", "drafting", "ready", "posted"]
    static let kinds: [(key: String, label: String)] = [("social", "Social"), ("video", "Video"), ("blog", "Blog"),
                                                         ("newsletter", "Newsletter"), ("other", "Other")]
    static let sides: [(key: String, label: String)] = [("personal", "Personal"), ("business", "Flammington Studios")]
    static let cadences: [(key: String, label: String)] = [("", "No target"), ("daily", "Daily"), ("three_weekly", "3 a week"),
                                                            ("twice_weekly", "2 a week"), ("weekly", "Weekly"),
                                                            ("fortnightly", "Fortnightly"), ("monthly", "Monthly")]

    static func status(_ key: String) -> String {
        switch key {
        case "idea": "Idea"
        case "drafting": "Drafting"
        case "ready": "Ready"
        case "posted": "Posted"
        default: key.capitalized
        }
    }

    static func statusSymbol(_ key: String) -> String {
        switch key {
        case "idea": "lightbulb"
        case "drafting": "pencil.line"
        case "ready": "checkmark.circle"
        case "posted": "checkmark.seal.fill"
        default: "circle"
        }
    }

    /// The next step along idea → drafting → ready → posted, if there is one.
    static func next(_ status: String) -> String? {
        guard let index = statuses.firstIndex(of: status), index + 1 < statuses.count else { return nil }
        return statuses[index + 1]
    }

    static func kindSymbol(_ kind: String?) -> String {
        switch kind {
        case "social": "camera.fill"
        case "video": "play.rectangle.fill"
        case "blog": "doc.richtext.fill"
        case "newsletter": "envelope.fill"
        default: "megaphone.fill"
        }
    }

    static func side(_ key: String) -> String { key == "business" ? "Flammington Studios" : "Personal" }

    static func label(_ key: String, in list: [(key: String, label: String)]) -> String {
        list.first { $0.key == key }?.label ?? key
    }

    /// "Tue 8 Dec", "Today" or "Tomorrow", for a calendar heading.
    static func day(_ key: String?, today: String) -> String {
        guard let key, let date = NavCalendar.date(key) else { return "No date yet" }
        if key == today { return "Today" }
        if let start = NavCalendar.date(today), let tomorrow = NavCalendar.calendar.date(byAdding: .day, value: 1, to: start),
           NavCalendar.key(tomorrow) == key { return "Tomorrow" }
        return NavCalendar.format(date, "EEE d MMM")
    }

    /// "1 of 2 this week" for a channel with a weekly target; the cadence otherwise.
    static func pace(_ channel: CommsChannel) -> String {
        if channel.status == "paused" { return "Paused" }
        if let target = channel.perWeek { return "\(channel.postedThisWeek) of \(target) this week" }
        return channel.cadenceLabel
    }

    /// The calendar in date order, grouped: planned dates first, then undated, then recently posted.
    static func grouped(_ posts: [ContentPost], today: String) -> [(title: String, posts: [ContentPost])] {
        var groups: [(title: String, posts: [ContentPost])] = []
        for post in posts {
            let title = post.status == "posted" ? "Posted lately" : day(post.plannedOn, today: today)
            if let last = groups.indices.last, groups[last].title == title {
                groups[last].posts.append(post)
            } else {
                groups.append((title, [post]))
            }
        }
        return groups
    }

    /// Posts for the side Marcus is looking at ("all", "personal" or "business").
    static func filter(_ posts: [ContentPost], side: String) -> [ContentPost] {
        side == "all" ? posts : posts.filter { $0.side == side }
    }
}

/// Routes on the carousel's stack: "post:<id>" opens a post, "comms:channels" manages channels.
enum CommsRoute {
    static let channels = "comms:channels"
    static func post(_ id: Int) -> String { "post:\(id)" }
    static func postId(from value: String) -> Int? { value.hasPrefix("post:") ? Int(value.dropFirst(5)) : nil }
}

extension CommsScreen {
    /// Add an idea locally while it's on its way to the ship.
    func adding(_ idea: NewIdea, localId: Int) -> CommsScreen {
        var copy = self
        copy.ideas.insert(ContentPost(id: localId, title: idea.title, notes: idea.notes, caption: "", status: "idea", side: idea.side,
                                      channelId: nil, channel: nil, channelKind: nil, groupId: nil, alsoOn: [], plannedOn: nil,
                                      postedOn: nil, postUrl: "", origin: idea.origin), at: 0)
        return copy
    }

    func post(_ id: Int) -> ContentPost? { (calendar + ideas).first { $0.id == id } }

    /// Apply a post edit locally, the same way the ship will.
    mutating func apply(_ edit: PostEdit, to id: Int) {
        for list in [\CommsScreen.calendar, \CommsScreen.ideas] {
            guard let index = self[keyPath: list].firstIndex(where: { $0.id == id }) else { continue }
            var post = self[keyPath: list][index]
            if let title = edit.title { post.title = title }
            if let notes = edit.notes { post.notes = notes }
            if let caption = edit.caption { post.caption = caption }
            if let url = edit.postUrl { post.postUrl = url }
            if edit.clearDate { post.plannedOn = nil } else if let date = edit.plannedOn { post.plannedOn = date }
            if let status = edit.status {
                post.status = status
                post.postedOn = status == "posted" ? (post.postedOn ?? today) : nil
            }
            if post.status == "dismissed" {
                self[keyPath: list].remove(at: index)
            } else {
                self[keyPath: list][index] = post
            }
        }
    }
}
