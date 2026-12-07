import Foundation

/// The Quarters (Phase 5), from /api/v2/quarters. Later slices add home, people, kids and trips as optional fields.
nonisolated struct QuartersScreen: Codable, Sendable {
    var date: String
    var pressing: [PressingItem]
    var admin: [AdminRecord]
    var kinds: [AdminKind]
    var home: QuartersHome?  // slice B; an older cache has none
    var people: QuartersPeople?  // slice C
    var partner: QuartersPartner?  // slice D
    var kids: QuartersKids?  // slice E
    var trips: QuartersTrips?  // slice F
}

/// The home (slice B): repeating jobs, projects, the wishlist, warranties and one shopping list.
nonisolated struct QuartersHome: Codable, Sendable {
    var jobs: [HomeJobRecord]
    var projects: [HomeProjectRecord]
    var wishes: [WishRecord]
    var warranties: [WarrantyRecord]
    var shopping: [ShoppingLine]
    var groceries: [GroceryLine]
    var every: [EveryChoice]
}

nonisolated struct EveryChoice: Codable, Hashable, Sendable {
    let days: Int
    let label: String
}

/// Sent to the ship by whole record; the display-only fields are ignored there.
nonisolated struct HomeJobRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var everyDays: Int
    var every: String
    var nextDue: String?
    var lastDone: String?
    var warnDays: Int
    var eveningBefore: Bool
    var notes: String
    var when: String
    var pressing: Bool
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> HomeJobRecord {
        HomeJobRecord(id: nil, clientId: UUID().uuidString, title: "", everyDays: 7, every: "Every week", nextDue: QuartersDay.string(.now),
                      lastDone: nil, warnDays: 0, eveningBefore: false, notes: "", when: "", pressing: false)
    }
}

nonisolated struct ProjectStep: Codable, Hashable, Sendable {
    var text: String
    var done: Bool
}

nonisolated struct HomeProjectRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var steps: [ProjectStep]
    var budgetCents: Int?
    var notes: String
    var status: String
    var doneSteps: Int
    var nextStep: String
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> HomeProjectRecord {
        HomeProjectRecord(id: nil, clientId: UUID().uuidString, title: "", steps: [], budgetCents: nil, notes: "", status: "open",
                          doneSteps: 0, nextStep: "")
    }
}

nonisolated struct WishRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var forPerson: String
    var priceCents: Int?
    var link: String
    var notes: String
    var status: String
    var goalId: Int?
    var savedCents: Int?
    var key: String { id.map(String.init) ?? clientId }

    static func blank(for person: String = "home") -> WishRecord {
        WishRecord(id: nil, clientId: UUID().uuidString, title: "", forPerson: person, priceCents: nil, link: "", notes: "",
                   status: "wanted", goalId: nil, savedCents: nil)
    }
}

nonisolated struct WarrantyRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var item: String
    var boughtAt: String
    var boughtOn: String?
    var endsOn: String?
    var link: String
    var notes: String
    var expired: Bool
    var when: String
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> WarrantyRecord {
        WarrantyRecord(id: nil, clientId: UUID().uuidString, item: "", boughtAt: "", boughtOn: QuartersDay.string(.now), endsOn: nil,
                       link: "", notes: "", expired: false, when: "")
    }
}

nonisolated struct ShoppingLine: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var name: String
    var amount: String
    var ticked: Bool
    var key: String { id.map(String.init) ?? clientId }
}

/// Money typed as dollars, kept as cents.
nonisolated enum Dollars {
    static func cents(_ text: String) -> Int? {
        let clean = text.replacingOccurrences(of: "$", with: "").replacingOccurrences(of: ",", with: "").trimmingCharacters(in: .whitespaces)
        return Double(clean).map { Int(($0 * 100).rounded()) }
    }

    static func text(_ cents: Int?) -> String {
        guard let cents else { return "" }
        return cents % 100 == 0 ? String(cents / 100) : String(format: "%.2f", Double(cents) / 100)
    }

    static func label(_ cents: Int) -> String {
        (Double(cents) / 100).formatted(.currency(code: "AUD").precision(.fractionLength(cents % 100 == 0 ? 0 : 2)))
    }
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


// MARK: Slice C: family and friends

/// Family and friends (slice C): people with a catch-up rhythm, dates that come round each year, and get-togethers.
nonisolated struct QuartersPeople: Codable, Sendable {
    var people: [PersonRecord]
    var dates: [KeyDateRecord]
    var gatherings: [GatheringRecord]
    var catchup: [EveryChoice]
}

nonisolated struct Birthday: Codable, Hashable, Sendable {
    var month: Int
    var day: Int
    var year: Int?
}

nonisolated struct GiftRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var text: String
    var priceCents: Int?
    var link: String
    var status: String  // idea, bought or given
    var key: String { id.map(String.init) ?? clientId }

    static func blank(_ text: String) -> GiftRecord {
        GiftRecord(id: nil, clientId: UUID().uuidString, text: text, priceCents: nil, link: "", status: "idea")
    }
}

nonisolated struct PersonRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var name: String
    var circle: String  // family or friend
    var relationship: String
    var catchupDays: Int
    var catchup: String
    var lastInTouch: String?
    var inTouch: String
    var catchupDue: Bool
    var birthday: Birthday?
    var nextBirthday: String
    var gifts: [GiftRecord]
    var notes: String
    var datenightDays: Int?  // his wife only (slice D)
    var breakDays: Int?
    var school: String?  // a child only (slice E)
    var schoolInfo: String?
    var key: String { id.map(String.init) ?? clientId }

    static func blank(circle: String) -> PersonRecord {
        PersonRecord(id: nil, clientId: UUID().uuidString, name: "", circle: circle, relationship: circle == "partner" ? "Wife" : "",
                     catchupDays: 0, catchup: "No rhythm", lastInTouch: nil, inTouch: "Not logged yet", catchupDue: false, birthday: nil,
                     nextBirthday: "", gifts: [], notes: "", datenightDays: circle == "partner" ? 14 : nil, breakDays: circle == "partner" ? 61 : nil,
                     school: circle == "child" ? "" : nil, schoolInfo: circle == "child" ? "" : nil)
    }
}

nonisolated struct KeyDateRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var kind: String  // birthday, anniversary or other
    var title: String  // as shown ("Tom's birthday"); sent as the date's own title
    var ownTitle: String
    var person: String?  // the person's id (or client id, before it syncs)
    var personName: String
    var month: Int
    var day: Int
    var year: Int?
    var warnDays: Int
    var next: String
    var daysAway: Int
    var when: String
    var done: Bool
    var giftIdeas: Int
    var notes: String
    var key: String { id.map(String.init) ?? clientId }
    var pressing: Bool { daysAway <= warnDays && !done }

    static func blank() -> KeyDateRecord {
        let today = QuartersDay.calendar.dateComponents([.month, .day], from: .now)
        return KeyDateRecord(id: nil, clientId: UUID().uuidString, kind: "anniversary", title: "", ownTitle: "", person: nil, personName: "",
                             month: today.month ?? 1, day: today.day ?? 1, year: nil, warnDays: 14, next: "", daysAway: 0, when: "",
                             done: false, giftIdeas: 0, notes: "")
    }
}

nonisolated struct Guest: Codable, Hashable, Sendable {
    var name: String
    var bringing: String
}

nonisolated struct GatheringRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var on: String?
    var atTime: String
    var place: String
    var people: [String]  // person ids (or client ids)
    var names: [String]
    var guests: [Guest]
    var notes: String
    var status: String  // planned, done or cancelled
    var when: String
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> GatheringRecord {
        GatheringRecord(id: nil, clientId: UUID().uuidString, title: "", on: QuartersDay.string(.now), atTime: "", place: "", people: [],
                        names: [], guests: [], notes: "", status: "planned", when: "")
    }
}


// MARK: Slice D: his wife

/// His wife (slice D): date nights on a rhythm with ideas that fit a free evening and the weather, things she
/// mentions (her gift ideas), and break days for her. Everything but `ideas` and the choices is missing until he adds her.
nonisolated struct QuartersPartner: Codable, Sendable {
    var person: PersonRecord?
    var datenight: [EveryChoice]
    var breaks: [EveryChoice]
    var ideas: [IdeaRecord]
    var lastDate: String?
    var dateWords: String?
    var dateDue: Bool?
    var planned: GatheringRecord?
    var evening: FreeEvening?
    var picks: [IdeaRecord]?
    var breakPlanned: String?
    var breakWords: String?
    var breakDue: Bool?
}

nonisolated struct FreeEvening: Codable, Hashable, Sendable {
    var date: String
    var words: String
    var weather: String
    var outdoor: Bool?
}

nonisolated struct IdeaRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var forWhom: String  // date or kids
    var text: String
    var setting: String  // indoor, outdoor or either
    var cost: Int  // 0 free … 3 $$$
    var notes: String
    var lastUsed: String?
    var key: String { id.map(String.init) ?? clientId }
    var costLabel: String { cost == 0 ? "Free" : String(repeating: "$", count: cost) }

    static func blank(for whom: String) -> IdeaRecord {
        IdeaRecord(id: nil, clientId: UUID().uuidString, forWhom: whom, text: "", setting: "either", cost: 1, notes: "", lastUsed: nil)
    }
}


// MARK: Slice E: kids

/// The kids: a profile each, and activity ideas for the next day off that suit its weather.
nonisolated struct QuartersKids: Codable, Sendable {
    var children: [KidRecord]
    var ideas: [IdeaRecord]
    var day: FreeEvening?  // the next day off with two free hours (same shape as a free evening)
    var picks: [IdeaRecord]
}

/// A child: their person record (birthday, gift ideas, school) plus what the ship keeps for them.
nonisolated struct KidRecord: Codable, Hashable, Sendable, Identifiable {
    var person: PersonRecord
    var age: String
    var routines: [RoutineRow]
    var milestones: [MilestoneRecord]
    var admin: [AdminRecord]
    var id: String { person.key }

    private enum Keys: String, CodingKey { case age, routines, milestones, admin }

    init(person: PersonRecord, age: String = "", routines: [RoutineRow] = [], milestones: [MilestoneRecord] = [], admin: [AdminRecord] = []) {
        self.person = person
        self.age = age
        self.routines = routines
        self.milestones = milestones
        self.admin = admin
    }

    init(from decoder: Decoder) throws {
        person = try PersonRecord(from: decoder)
        let container = try decoder.container(keyedBy: Keys.self)
        age = try container.decodeIfPresent(String.self, forKey: .age) ?? ""
        routines = try container.decodeIfPresent([RoutineRow].self, forKey: .routines) ?? []
        milestones = try container.decodeIfPresent([MilestoneRecord].self, forKey: .milestones) ?? []
        admin = try container.decodeIfPresent([AdminRecord].self, forKey: .admin) ?? []
    }

    func encode(to encoder: Encoder) throws {
        try person.encode(to: encoder)
        var container = encoder.container(keyedBy: Keys.self)
        try container.encode(age, forKey: .age)
        try container.encode(routines, forKey: .routines)
        try container.encode(milestones, forKey: .milestones)
        try container.encode(admin, forKey: .admin)
    }
}

nonisolated struct MilestoneRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var person: String  // the child's id (or client id)
    var title: String
    var on: String?
    var when: String
    var notes: String
    var key: String { id.map(String.init) ?? clientId }

    static func blank(for person: String) -> MilestoneRecord {
        MilestoneRecord(id: nil, clientId: UUID().uuidString, person: person, title: "", on: QuartersDay.string(.now), when: "", notes: "")
    }
}

// MARK: Trips (slice F)

/// Trips: the ones ahead, a few past ones, Marcus's usual packing list and the climates he can pick.
nonisolated struct QuartersTrips: Codable, Sendable {
    var trips: [TripRecord]
    var past: [TripRecord]
    var usual: [String]
    var climates: [TripClimate]
}

nonisolated struct TripClimate: Codable, Hashable, Sendable, Identifiable {
    let key: String
    let label: String
    var id: String { key }
}

/// A trip, kept like a goal: dates, a budget (and its Vault savings goal), bookings, packing and an itinerary.
nonisolated struct TripRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var title: String
    var place: String
    var starts: String?
    var ends: String?
    var nights: Int?
    var when: String
    var over: Bool
    var budgetCents: Int?
    var goalId: Int?
    var savedCents: Int?
    var climate: String
    var wet: Bool
    var nearHome: Bool
    var notes: String
    var status: String
    var spentCents: Int
    var bookings: [TripItemRecord]
    var packing: [TripItemRecord]
    var itinerary: [TripItemRecord]
    var outfit: TripOutfit?
    var key: String { id.map(String.init) ?? clientId }

    static func blank() -> TripRecord {
        TripRecord(id: nil, clientId: UUID().uuidString, title: "", place: "", starts: nil, ends: nil, nights: nil, when: "", over: false,
                   budgetCents: nil, goalId: nil, savedCents: nil, climate: "", wet: false, nearHome: false, notes: "", status: "planning",
                   spentCents: 0, bookings: [], packing: [], itinerary: [], outfit: nil)
    }

    /// "Noosa Heads · In 20 days · 5 nights"
    var summary: String {
        var bits: [String] = []
        if !place.isEmpty && place != title { bits.append(place) }
        if !when.isEmpty { bits.append(when) }
        if let nights, nights > 0 { bits.append(nights == 1 ? "1 night" : "\(nights) nights") }
        return bits.joined(separator: " · ")
    }
}

/// One line of a trip: a booking, something to pack, or an itinerary item (a ghost block in Navigation once it has a time).
nonisolated struct TripItemRecord: Codable, Hashable, Sendable, Identifiable {
    var id: Int?
    var clientId: String
    var tripId: Int?
    var trip: String?  // sent when adding: the trip's id or client id
    var kind: String
    var title: String
    var done: Bool
    var on: String?
    var atTime: String
    var endTime: String
    var place: String
    var costCents: Int?
    var ref: String
    var notes: String
    var block: String?  // proposed (waiting in Navigation) or approved
    var key: String { id.map(String.init) ?? clientId }

    static func blank(kind: String, trip: String, on: String? = nil) -> TripItemRecord {
        TripItemRecord(id: nil, clientId: UUID().uuidString, tripId: nil, trip: trip, kind: kind, title: "", done: false, on: on,
                       atTime: "", endTime: "", place: "", costCents: nil, ref: "", notes: "", block: nil)
    }

    /// "Sat 26 Dec · 7:15 am · Waiting in Navigation"
    var itineraryDetail: String {
        var bits: [String] = []
        if let day = QuartersDay.date(on) { bits.append(day.formatted(.dateTime.weekday(.abbreviated).day().month(.abbreviated))) }
        if let start = TripTime.date(atTime) {
            var time = start.formatted(date: .omitted, time: .shortened)
            if let end = TripTime.date(endTime) { time += "–" + end.formatted(date: .omitted, time: .shortened) }
            bits.append(time)
        }
        if !place.isEmpty { bits.append(place) }
        if block == "proposed" { bits.append("Waiting in Navigation") } else if block == "approved" { bits.append("In Navigation") }
        return bits.joined(separator: " · ")
    }
}

/// The Stylist's pick for the trip, to pack.
nonisolated struct TripOutfit: Codable, Hashable, Sendable {
    var basis: String  // forecast, climate or season
    var words: String
    var reason: String
    var warnings: [String]
    var pieces: [TripPiece]
}

nonisolated struct TripPiece: Codable, Hashable, Sendable {
    var id: Int
    var name: String
    var slot: String
}

/// "07:15" ⇄ a Date today, for the time pickers.
nonisolated enum TripTime {
    static func date(_ text: String) -> Date? {
        let bits = text.split(separator: ":").compactMap { Int($0) }
        guard bits.count == 2 else { return nil }
        return QuartersDay.calendar.date(bySettingHour: bits[0], minute: bits[1], second: 0, of: .now)
    }

    static func string(_ date: Date) -> String {
        let parts = QuartersDay.calendar.dateComponents([.hour, .minute], from: date)
        return String(format: "%02d:%02d", parts.hour ?? 0, parts.minute ?? 0)
    }
}
