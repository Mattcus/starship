import Foundation

/// The Library screen (`GET /api/v2/library`, Phase 5 slice H): skills with their level checklists and practice, and
/// the learning list. Levels are worked out on the ship by plain rules from what he's ticked.
nonisolated struct LibraryScreen: Codable, Hashable, Sendable {
    var date: String
    var skills: [SkillRecord]
    var learning: [LearnRecord]
    var kinds: [LearnKind]
    var librarian: Librarian?
}

nonisolated struct Librarian: Codable, Hashable, Sendable {
    var id: Int
    var name: String
}

nonisolated struct LearnKind: Codable, Hashable, Sendable, Identifiable {
    var key: String
    var label: String
    var id: String { key }
}

nonisolated struct SkillRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var area: String
    var why: String
    var notes: String
    var level: Int
    var minutesWeek: Int
    var checklist: String  // none, waiting (Iris's card is in chat) or set
    var levels: [SkillLevelGroup]
    var next: SkillLevelGroup?
    var practice: SkillPractice
    var block: PracticeBlock?
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> SkillRecord {
        SkillRecord(id: nil, clientId: UUID().uuidString, title: "", area: "", why: "", notes: "", level: 0, minutesWeek: 60,
                    checklist: "none", levels: [], next: nil, practice: SkillPractice(week: 0, total: 0, recent: []), block: nil)
    }

    /// The level from the checklist, as the ship works it out: every step of a level and those below it ticked.
    static func level(of groups: [SkillLevelGroup]) -> Int {
        var level = 0
        for number in 1...10 {
            guard let group = groups.first(where: { $0.level == number }), !group.steps.isEmpty, group.steps.allSatisfy(\.done) else { break }
            level = number
        }
        return level
    }

    /// Tick or untick a step here, so the level moves at once (the ship works it out the same way).
    mutating func tick(_ step: SkillStep, done: Bool) {
        for index in levels.indices {
            if let row = levels[index].steps.firstIndex(where: { $0.key == step.key }) {
                levels[index].steps[row].done = done
                levels[index].done = levels[index].steps.allSatisfy(\.done)
            }
        }
        level = Self.level(of: levels)
        next = levels.first { $0.level == level + 1 }
    }

    /// "25 of 120 min this week"
    var practiceWords: String {
        minutesWeek > 0 ? "\(practice.week) of \(minutesWeek) min this week" : "\(practice.week) min this week"
    }

    var practiceProgress: Double {
        minutesWeek > 0 ? min(1, Double(practice.week) / Double(minutesWeek)) : 0
    }
}

nonisolated struct SkillLevelGroup: Codable, Hashable, Sendable {
    var level: Int
    var done: Bool
    var steps: [SkillStep]
}

nonisolated struct SkillStep: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var skillId: Int?
    var skill: String?  // sent when adding: the skill's id or client id
    var level: Int
    var title: String
    var done: Bool
    var doneOn: String?
    var by: String  // "Iris" when she wrote it, "" when he did
    var key: String { id.map(String.init) ?? clientId }

    static func blank(skill: String, level: Int) -> SkillStep {
        SkillStep(id: nil, clientId: UUID().uuidString, skillId: nil, skill: skill, level: level, title: "", done: false, doneOn: nil, by: "")
    }
}

nonisolated struct SkillPractice: Codable, Hashable, Sendable {
    var week: Int
    var total: Int
    var recent: [PracticeEntry]
}

nonisolated struct PracticeEntry: Codable, Hashable, Sendable {
    var id: Int?
    var clientId: String
    var on: String
    var minutes: Int
    var note: String
    var from: String  // log or block
}

nonisolated struct PracticeBlock: Codable, Hashable, Sendable {
    var id: Int
    var startAt: Date
    var endAt: Date
    var status: String  // proposed (waiting in Navigation) or approved

    /// "Tue 8 Dec, 7:00 am · Waiting in Navigation"
    var words: String {
        let day = startAt.formatted(.dateTime.weekday(.abbreviated).day().month(.abbreviated))
        let time = startAt.formatted(date: .omitted, time: .shortened)
        return "\(day), \(time) · " + (status == "proposed" ? "Waiting in Navigation" : "In Navigation")
    }
}

/// What the phone sends to log practice.
nonisolated struct PracticeBody: Codable, Hashable, Sendable {
    var clientId: String
    var skill: String
    var on: String
    var minutes: Int
    var note: String
}

nonisolated struct LearnRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var skillId: Int?
    var skill: String?  // sent: the skill's id or client id, or "" for none
    var kind: String
    var title: String
    var link: String
    var status: String  // want, doing, done
    var percent: Int?
    var notes: String
    var key: String { id.map(String.init) ?? clientId }

    static func blank(skill: String? = nil) -> LearnRecord {
        LearnRecord(id: nil, clientId: UUID().uuidString, skillId: nil, skill: skill, kind: "course", title: "", link: "",
                    status: "want", percent: nil, notes: "")
    }

    var symbol: String {
        switch kind {
        case "book": "book.closed.fill"
        case "tutorial": "doc.text.fill"
        case "video": "play.rectangle.fill"
        default: "graduationcap.fill"
        }
    }

    /// "Course · 30% · Piano"
    func detail(kinds: [LearnKind], skills: [SkillRecord]) -> String {
        var bits = [kinds.first { $0.key == kind }?.label ?? kind.capitalized]
        switch status {
        case "done": bits.append("Done")
        case "doing": bits.append(percent.map { "\($0)%" } ?? "Started")
        default: bits.append("Up next")
        }
        if let skillId, let skill = skills.first(where: { $0.id == skillId }) { bits.append(skill.title) }
        return bits.joined(separator: " · ")
    }
}
