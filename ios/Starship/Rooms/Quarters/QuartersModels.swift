import Foundation

/// The Quarters (Phase 5), from /api/v2/quarters. Later slices add home, people, kids and trips as optional fields.
nonisolated struct QuartersScreen: Codable, Sendable {
    var date: String
    var pressing: [PressingItem]
    var admin: [AdminRecord]
    var kinds: [AdminKind]
}

/// Something due soon or overdue, from any section of the Quarters.
nonisolated struct PressingItem: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let section: String
    let kind: String
    let id: Int
    let title: String
    let person: String
    let due: String
    let when: String
    let overdue: Bool
}

nonisolated struct AdminKind: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let label: String
    let warnDays: Int
    var id: String { key }
}

/// A renewal, appointment, enrolment or document.
nonisolated struct AdminRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var kind: String
    var title: String
    var person: String
    var due: String?
    var dueTime: String
    var warnDays: Int
    var repeatMonths: Int
    var place: String
    var keptAt: String
    var costCents: Int?
    var notes: String
    var status: String
    var doneOn: String?
    var when: String
    var pressing: Bool

    var key: String { id.map(String.init) ?? clientId }

    static func blank(kind: String, warnDays: Int) -> AdminRecord {
        AdminRecord(id: nil, clientId: UUID().uuidString, kind: kind, title: "", person: "", due: kind == "document" ? nil : QuartersDay.string(.now),
                    dueTime: "", warnDays: warnDays, repeatMonths: kind == "renewal" ? 12 : 0, place: "", keptAt: "", costCents: nil,
                    notes: "", status: "open", doneOn: nil, when: "", pressing: false)
    }

    /// What goes to the server: the editable fields only.
    var body: AdminBody {
        AdminBody(id: id, clientId: clientId, kind: kind, title: title.trimmingCharacters(in: .whitespaces), person: person, due: due,
                  dueTime: kind == "appointment" ? dueTime : "", warnDays: warnDays, repeatMonths: repeatMonths, place: place,
                  keptAt: keptAt, costCents: costCents, notes: notes)
    }
}

nonisolated struct AdminBody: Encodable, Sendable {
    let id: Int?
    let clientId: String
    let kind: String
    let title: String
    let person: String
    let due: String?
    let dueTime: String
    let warnDays: Int
    let repeatMonths: Int
    let place: String
    let keptAt: String
    let costCents: Int?
    let notes: String
}

/// Plain "yyyy-MM-dd" days in Melbourne time, and the same rules the server uses to say when.
nonisolated enum QuartersDay {
    static var calendar: Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Australia/Melbourne") ?? .current
        return calendar
    }

    static func string(_ date: Date, calendar: Calendar = QuartersDay.calendar) -> String {
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

    static func date(_ text: String?, calendar: Calendar = QuartersDay.calendar) -> Date? {
        guard let text, text.count >= 10 else { return nil }
        let bits = text.prefix(10).split(separator: "-").compactMap { Int($0) }
        guard bits.count == 3 else { return nil }
        return calendar.date(from: DateComponents(year: bits[0], month: bits[1], day: bits[2], hour: 12))
    }

    /// Days from today to the due date (negative when overdue).
    static func gap(_ due: String?, today: Date = .now, calendar: Calendar = QuartersDay.calendar) -> Int? {
        guard let day = date(due, calendar: calendar), let now = date(string(today, calendar: calendar), calendar: calendar) else { return nil }
        return calendar.dateComponents([.day], from: now, to: day).day
    }

    /// Is it on the pressing list? Mirrors quarters.pressing on the server, so a change shows before the refresh.
    static func pressing(_ row: AdminRecord, today: Date = .now) -> Bool {
        guard row.status == "open", row.kind != "document", let gap = gap(row.due, today: today) else { return false }
        return gap <= row.warnDays
    }

    /// The month a repeating renewal rolls on to when it's done.
    static func rolled(_ due: String, months: Int, today: Date = .now, calendar: Calendar = QuartersDay.calendar) -> String {
        guard months > 0, var day = date(due, calendar: calendar), let now = date(string(today, calendar: calendar), calendar: calendar) else { return due }
        let start = day
        var step = months  // done early still counts for this round
        day = calendar.date(byAdding: .month, value: step, to: start) ?? day
        while day <= now {
            step += months
            day = calendar.date(byAdding: .month, value: step, to: start) ?? day
        }
        return string(day, calendar: calendar)
    }
}
