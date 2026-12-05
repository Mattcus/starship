import Foundation

/// The Shuttle board from `GET /api/v2/shuttle`: every stage with its opportunities.
nonisolated struct ShuttleBoard: Codable, Hashable, Sendable {
    var stages: [PipelineStage]
    var followUps: [Int]
    var results: PipelineResults?
}

nonisolated struct PipelineStage: Codable, Hashable, Identifiable, Sendable {
    let key: String
    let label: String
    let open: Bool
    var count: Int
    var items: [PipelineCard]
    var id: String { key }
}

nonisolated struct PipelineResults: Codable, Hashable, Sendable {
    var won: Int?
    var decided: Int?
    var waiting: Int?
    var winRate: Int?
}

nonisolated struct OpportunityDate: Codable, Hashable, Sendable {
    let label: String
    let date: String
    let days: Int?
    var until: String?
}

nonisolated struct TimeCheck: Codable, Hashable, Sendable {
    let verdict: String
    var needed: Double?
    var free: Double?
}

/// One opportunity as a row on the board.
nonisolated struct PipelineCard: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var organisation: String?
    var type: String?
    var fit: Int?
    var what: String?
    var why: String?
    var dates: [OpportunityDate]?
    var `where`: String?
    var money: String?
    var time: TimeCheck?
    var sourceUrl: String?
    var phoneStage: String
    var followUpDue: Bool?
    var daysWaiting: Int?
    var outcomeValueCents: Int?
    var revisitOn: String?
}

nonisolated struct OpportunityToDo: Codable, Hashable, Sendable {
    let title: String
    let status: String
    var note: String?
}

nonisolated struct LinkedThing: Codable, Hashable, Sendable {
    let id: Int
    let title: String
}

nonisolated struct LinkedContact: Codable, Hashable, Sendable {
    let id: Int
    let name: String
    var organisation: String?
}

/// Everything about one opportunity, from `GET /api/v2/shuttle/opportunities/{id}`.
nonisolated struct OpportunityDetail: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var organisation: String?
    var type: String?
    var fit: Int?
    var why: String?
    var whyFull: String?
    var description: String?
    var nextAction: String?
    var dates: [OpportunityDate]?
    var `where`: String?
    var money: String?
    var time: TimeCheck?
    var sourceUrl: String?
    var phoneStage: String
    var followUpDue: Bool?
    var daysWaiting: Int?
    var effortHours: Double?
    var toDo: [OpportunityToDo]?
    var toDoIsGuess: Bool?
    var notes: String?
    var quest: LinkedThing?
    var contact: LinkedContact?
    var pitchDraft: String?
    var coverLetterDraft: String?
    var closedReason: String?
    var outcomeNote: String?
    var outcomeValueCents: Int?
    var revisitOn: String?
}

/// What "fill in from a link" suggests. Nothing is saved until Marcus adds it.
nonisolated struct ExtractedOpportunity: Codable, Hashable, Sendable {
    var title: String?
    var sourceUrl: String?
    var description: String?
    var opportunityType: String?
    var deadline: String?
    var notes: String?
}

/// A new opportunity Marcus adds himself. Queued, so it works offline; the client id means it's saved once.
nonisolated struct NewOpportunity: Codable, Hashable, Sendable {
    var title = ""
    var organisation = ""
    var sourceUrl = ""
    var description = ""
    var opportunityType = "other"
    var deadline: String?
    var notes = ""
    var clientId = UUID().uuidString
}

/// The design's stage names over the server's, and the words used for each.
enum Pipeline {
    static let openStages = ["found", "shortlisted", "drafting", "sent", "follow_up"]

    static func label(_ stage: String) -> String {
        switch stage {
        case "found": "Found"
        case "shortlisted": "Shortlisted"
        case "drafting": "Drafting"
        case "sent": "Sent"
        case "follow_up": "Follow-up"
        case "won": "Won"
        case "lost": "Lost"
        case "parked": "Parked"
        default: "Closed"
        }
    }

    static func symbol(_ stage: String) -> String {
        switch stage {
        case "found": "binoculars.fill"
        case "shortlisted": "star.fill"
        case "drafting": "pencil"
        case "sent": "paperplane.fill"
        case "follow_up": "arrow.uturn.forward"
        case "won": "trophy.fill"
        case "lost": "xmark.circle.fill"
        case "parked": "pause.circle.fill"
        default: "archivebox.fill"
        }
    }

    /// The obvious next step from each open stage.
    static func next(after stage: String) -> (to: String, title: String)? {
        switch stage {
        case "found": ("shortlisted", "Shortlist")
        case "shortlisted": ("drafting", "Start drafting")
        case "drafting": ("sent", "Mark as sent")
        case "sent": ("follow_up", "I followed up")
        default: nil
        }
    }

    static let kinds: [(key: String, label: String)] = [
        ("job", "Job"), ("freelance", "Freelance"), ("outreach", "Outreach"), ("event", "Event"), ("development", "Development"),
        ("press", "Press"), ("marketing", "Marketing"), ("interview", "Interview"), ("tool", "Tool"), ("other", "Other"),
    ]

    static let lostReasons: [(key: String, label: String)] = [("rejected", "Not successful"), ("no_reply", "No reply"), ("withdrawn", "I withdrew")]

    static func money(_ cents: Int) -> String {
        (Double(cents) / 100).formatted(.currency(code: "AUD").precision(.fractionLength(0)))
    }

    /// "Closes in 5 days", "Happens tomorrow", "Look again 1 Mar".
    static func when(_ date: OpportunityDate) -> String {
        guard let days = date.days else { return date.label }
        switch days {
        case ..<0: return "\(date.label) \(-days)d ago"
        case 0: return "\(date.label) today"
        case 1: return "\(date.label) tomorrow"
        case 2...13: return "\(date.label) in \(days) days"
        default:
            let parsed = NavCalendar.date(date.date)
            return "\(date.label) \(parsed.map { $0.formatted(.dateTime.day().month(.abbreviated)) } ?? date.date)"
        }
    }
}

extension ShuttleBoard {
    /// The board with one opportunity moved to another stage (before the ship confirms it).
    func moving(_ id: Int, to stage: String) -> ShuttleBoard {
        var copy = self
        guard var card = stages.flatMap(\.items).first(where: { $0.id == id }) else { return self }
        card.phoneStage = stage
        card.followUpDue = false
        copy.stages = stages.map { column in
            var column = column
            if column.items.contains(where: { $0.id == id }) {
                column.items.removeAll { $0.id == id }
                column.count -= 1
            }
            if column.key == stage {
                column.items.insert(card, at: 0)
                column.count += 1
            }
            return column
        }
        copy.followUps.removeAll { $0 == id }
        return copy
    }

    /// The board with a just-added opportunity shown in Shortlisted.
    func adding(_ new: NewOpportunity, localId: Int) -> ShuttleBoard {
        var copy = self
        let card = PipelineCard(id: localId, title: new.title, organisation: new.organisation, type: nil, fit: nil, what: nil,
                                   why: nil, dates: nil, where: nil, money: nil, time: nil, sourceUrl: new.sourceUrl,
                                   phoneStage: "shortlisted", followUpDue: false, daysWaiting: nil, outcomeValueCents: nil, revisitOn: nil)
        copy.stages = stages.map { column in
            var column = column
            if column.key == "shortlisted" { column.items.insert(card, at: 0); column.count += 1 }
            return column
        }
        return copy
    }
}
