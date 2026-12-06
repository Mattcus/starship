import Foundation

/// The Vault from `GET /api/v2/vault`: income streams, invoices, recent payments and the tax set-aside.
/// One request; renders from cache. Money is whole cents; dates are "yyyy-MM-dd".
nonisolated struct VaultScreen: Codable, Hashable, Sendable {
    var today: String
    var officer: CrewInfo?
    var summary: VaultSummary
    var streams: [IncomeStreamRow]
    var removed: [RemovedStream]
    var invoices: [VaultInvoice]
    var paidInvoices: [VaultInvoice]
    var payments: [VaultPayment]
    var tax: TaxInfo
    var projects: [ProjectChoice]
    // Phase 2 slice G. Optional, so a Vault cached by an older build still opens.
    var work: WorkState?
    var commissions: [CommissionInfo]?
    var freedom: FreedomInfo?
}

nonisolated struct VaultSummary: Codable, Hashable, Sendable {
    var thisMonthCents: Int
    var averageCents: Int
    var expectedMonthlyCents: Int
    var notSet: Int
    var dayJobMonthlyCents: Int?
    var owedCents: Int
    var overdueCents: Int
}

nonisolated struct IncomeStreamRow: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
    var kind: String
    var kindLabel: String
    var track: String
    var expectedMonthlyCents: Int?
    var rateCents: Int?
    var note: String
    var status: String
    var position: Int
    var logsPayments: Bool
    var thisMonthCents: Int
    var yearCents: Int
    var lastReceivedOn: String?
}

nonisolated struct RemovedStream: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var name: String
}

nonisolated struct VaultInvoice: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
    var amountCents: Int
    var status: String   // draft, sent, paid or cancelled
    var state: String    // draft, sent, due_soon, overdue, paid or cancelled
    var streamId: Int?
    var stream: String?
    var projectId: Int?
    var project: String?
    var issuedOn: String?
    var dueOn: String?
    var overdueDays: Int
    var chasedOn: String?
    var note: String
    var paidOn: String?
    var setAsideCents: Int?
    var kind: String? = nil  // "", hours (drafted from logged hours) or milestone (a commission's payment step)
}

nonisolated struct VaultPayment: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var amountCents: Int
    var receivedOn: String
    var kind: String
    var kindLabel: String
    var note: String
    var streamId: Int?
    var stream: String?
    var projectId: Int?
    var project: String?
    var setAsideCents: Int?
    var fromInvoice: Bool
}

nonisolated struct TaxInfo: Codable, Hashable, Sendable {
    var percent: Double?
    var since: String
    var receivedCents: Int
    var setAsideCents: Int?
}

nonisolated struct ProjectChoice: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    var title: String
}

// MARK: Writes (all queued, so they work offline)

nonisolated struct NewStream: Codable, Hashable, Sendable {
    var name = ""
    var kind = "other"
    var track = "creative"
    var expectedMonthlyCents: Int?
    var rateCents: Int?
    var note = ""
    var clientId = UUID().uuidString
}

/// A change to a stream. Only what's set is sent; the two `clear` flags send an explicit null ("not set yet").
nonisolated struct StreamEdit: Encodable, Sendable {
    var name: String?
    var kind: String?
    var track: String?
    var expectedMonthlyCents: Int?
    var clearExpected = false
    var rateCents: Int?
    var clearRate = false
    var note: String?
    var status: String?

    enum CodingKeys: String, CodingKey { case name, kind, track, expectedMonthlyCents, rateCents, note, status }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        try box.encodeIfPresent(name, forKey: .name)
        try box.encodeIfPresent(kind, forKey: .kind)
        try box.encodeIfPresent(track, forKey: .track)
        try box.encodeIfPresent(note, forKey: .note)
        try box.encodeIfPresent(status, forKey: .status)
        if clearExpected { try box.encodeNil(forKey: .expectedMonthlyCents) } else { try box.encodeIfPresent(expectedMonthlyCents, forKey: .expectedMonthlyCents) }
        if clearRate { try box.encodeNil(forKey: .rateCents) } else { try box.encodeIfPresent(rateCents, forKey: .rateCents) }
    }
}

nonisolated struct NewPayment: Codable, Hashable, Sendable {
    var streamId: Int
    var amountCents: Int
    var receivedOn: String
    var projectId: Int?
    var kind = "payment"
    var note = ""
    var clientId = UUID().uuidString
}

nonisolated struct PaymentEdit: Encodable, Sendable {
    var streamId: Int?
    var amountCents: Int?
    var receivedOn: String?
    var kind: String?
    var note: String?
}

nonisolated struct NewInvoice: Codable, Hashable, Sendable {
    var streamId: Int
    var title: String
    var amountCents: Int
    var dueOn: String?
    var projectId: Int?
    var status = "sent"
    var note = ""
    var clientId = UUID().uuidString
}

/// A change to an invoice. `clearDue` sends an explicit null to take the due date off.
nonisolated struct InvoiceEdit: Encodable, Sendable {
    var streamId: Int?
    var title: String?
    var amountCents: Int?
    var dueOn: String?
    var clearDue = false
    var status: String?
    var note: String?

    enum CodingKeys: String, CodingKey { case streamId, title, amountCents, dueOn, status, note }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        try box.encodeIfPresent(streamId, forKey: .streamId)
        try box.encodeIfPresent(title, forKey: .title)
        try box.encodeIfPresent(amountCents, forKey: .amountCents)
        try box.encodeIfPresent(status, forKey: .status)
        try box.encodeIfPresent(note, forKey: .note)
        if clearDue { try box.encodeNil(forKey: .dueOn) } else { try box.encodeIfPresent(dueOn, forKey: .dueOn) }
    }
}

/// The tax percentage; nil sends an explicit null to switch the set-aside off.
nonisolated struct TaxBody: Encodable, Sendable {
    var percent: Double?
    enum CodingKeys: String, CodingKey { case percent }
    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: CodingKeys.self)
        if let percent { try box.encode(percent, forKey: .percent) } else { try box.encodeNil(forKey: .percent) }
    }
}

// MARK: Words, money and symbols

enum Vault {
    static let kinds: [(key: String, label: String)] = [("salary", "Salary"), ("hourly", "Hourly"), ("commission", "Commission"), ("other", "Other")]
    static let tracks: [(key: String, label: String)] = [("creative", "Outside the day job"), ("day_job", "Day job")]
    static let receiptKinds: [(key: String, label: String)] = [("payment", "Payment"), ("deposit", "Deposit"), ("milestone", "Milestone"),
                                                                ("royalty", "Royalty"), ("product_sale", "Product sale"), ("other", "Other")]

    /// "$1,200" for whole dollars, "$1,200.50" otherwise.
    static func money(_ cents: Int) -> String {
        let whole = cents % 100 == 0
        return (Double(cents) / 100).formatted(.currency(code: "AUD").precision(.fractionLength(whole ? 0 : 2)))
    }

    /// What Marcus typed ("1,200", "$85.50") as cents, or nil if it isn't an amount.
    static func cents(from text: String) -> Int? {
        let cleaned = text.replacingOccurrences(of: "$", with: "").replacingOccurrences(of: ",", with: "")
            .trimmingCharacters(in: .whitespaces)
        guard !cleaned.isEmpty, let value = Decimal(string: cleaned, locale: Locale(identifier: "en_AU")), value >= 0 else { return nil }
        var rounded = Decimal()
        var scaled = value * 100
        NSDecimalRound(&rounded, &scaled, 0, .plain)
        return NSDecimalNumber(decimal: rounded).intValue
    }

    /// Cents back into the text field: "1200" or "85.50".
    static func text(_ cents: Int?) -> String {
        guard let cents else { return "" }
        return cents % 100 == 0 ? String(cents / 100) : String(format: "%d.%02d", cents / 100, cents % 100)
    }

    /// "$1,200 a month", or "Not set yet".
    static func expected(_ stream: IncomeStreamRow) -> String {
        guard let cents = stream.expectedMonthlyCents else { return "Not set yet" }
        return "\(money(cents)) a month"
    }

    static func state(_ key: String) -> String {
        switch key {
        case "draft": "Draft"
        case "sent": "Sent"
        case "due_soon": "Due soon"
        case "overdue": "Overdue"
        case "paid": "Paid"
        case "cancelled": "Cancelled"
        default: key.capitalized
        }
    }

    static func stateSymbol(_ key: String) -> String {
        switch key {
        case "draft": "doc"
        case "sent": "paperplane.fill"
        case "due_soon": "clock.fill"
        case "overdue": "exclamationmark.triangle.fill"
        case "paid": "checkmark.seal.fill"
        default: "doc.text"
        }
    }

    static func kindSymbol(_ kind: String) -> String {
        switch kind {
        case "salary": "briefcase.fill"
        case "hourly": "clock.fill"
        case "commission": "paintbrush.pointed.fill"
        default: "sparkles"
        }
    }

    static func label(_ key: String, in list: [(key: String, label: String)]) -> String {
        list.first { $0.key == key }?.label ?? key
    }

    /// "Today", "Tomorrow", "Yesterday" or "Tue 8 Dec".
    static func day(_ key: String?, today: String) -> String {
        guard let key, let date = NavCalendar.date(key) else { return "" }
        if key == today { return "Today" }
        if let start = NavCalendar.date(today) {
            if let next = NavCalendar.calendar.date(byAdding: .day, value: 1, to: start), NavCalendar.key(next) == key { return "Tomorrow" }
            if let last = NavCalendar.calendar.date(byAdding: .day, value: -1, to: start), NavCalendar.key(last) == key { return "Yesterday" }
        }
        return NavCalendar.format(date, "EEE d MMM")
    }

    /// The line under an invoice: "Due Tue 8 Dec", "12 days overdue", "Paid Today".
    static func when(_ invoice: VaultInvoice, today: String) -> String {
        switch invoice.state {
        case "overdue": "\(invoice.overdueDays) day\(invoice.overdueDays == 1 ? "" : "s") overdue"
        case "paid": "Paid \(day(invoice.paidOn, today: today).lowercased())"
        case "draft": "Not sent yet" + (invoice.dueOn.map { " · due \(day($0, today: today).lowercased())" } ?? "")
        default: invoice.dueOn.map { "Due \(day($0, today: today).lowercased())" } ?? "No due date"
        }
    }
}

/// Routes on the carousel's stack: "vault:streams" manages income streams.
enum VaultRoute {
    static let streams = "vault:streams"
}

extension VaultScreen {
    /// Streams Marcus can log money against: the Day Job's salary isn't logged here.
    var payable: [IncomeStreamRow] { streams.filter { $0.logsPayments && $0.status == "active" } }

    /// Apply a stream change locally, the same way the ship will.
    mutating func apply(_ edit: StreamEdit, to id: Int) {
        guard let index = streams.firstIndex(where: { $0.id == id }) else { return }
        var row = streams[index]
        if let name = edit.name { row.name = name }
        if let kind = edit.kind { row.kind = kind; row.kindLabel = Vault.label(kind, in: Vault.kinds) }
        if let track = edit.track { row.track = track; row.logsPayments = track != "day_job" }
        if edit.clearExpected { row.expectedMonthlyCents = nil } else if let cents = edit.expectedMonthlyCents { row.expectedMonthlyCents = cents }
        if edit.clearRate { row.rateCents = nil } else if let cents = edit.rateCents { row.rateCents = cents }
        if let note = edit.note { row.note = note }
        if let status = edit.status { row.status = status }
        if row.status == "removed" {
            streams.remove(at: index)
            removed.append(RemovedStream(id: id, name: row.name))
        } else {
            streams[index] = row
        }
        let outside = streams.filter { $0.status == "active" && $0.track != "day_job" }
        summary.expectedMonthlyCents = outside.reduce(0) { $0 + ($1.expectedMonthlyCents ?? 0) }
        summary.notSet = outside.filter { $0.expectedMonthlyCents == nil }.count
        summary.dayJobMonthlyCents = streams.first { $0.status == "active" && $0.track == "day_job" }?.expectedMonthlyCents
    }

    /// Add a payment locally while it's on its way to the ship.
    mutating func adding(_ payment: NewPayment, localId: Int) {
        let stream = streams.first { $0.id == payment.streamId }
        payments.insert(VaultPayment(id: localId, amountCents: payment.amountCents, receivedOn: payment.receivedOn, kind: payment.kind,
                                     kindLabel: Vault.label(payment.kind, in: Vault.receiptKinds), note: payment.note,
                                     streamId: payment.streamId, stream: stream?.name, projectId: payment.projectId,
                                     project: projects.first { $0.id == payment.projectId }?.title,
                                     setAsideCents: tax.percent.map { Int((Double(payment.amountCents) * $0 / 100).rounded()) },
                                     fromInvoice: false), at: 0)
        if payment.receivedOn.prefix(7) == today.prefix(7) {
            summary.thisMonthCents += payment.amountCents
            if let index = streams.firstIndex(where: { $0.id == payment.streamId }) { streams[index].thisMonthCents += payment.amountCents }
        }
    }

    /// Add an invoice locally while it's on its way to the ship.
    mutating func adding(_ invoice: NewInvoice, localId: Int) {
        invoices.append(VaultInvoice(id: localId, title: invoice.title, amountCents: invoice.amountCents, status: invoice.status,
                                     state: invoice.status == "draft" ? "draft" : "sent", streamId: invoice.streamId,
                                     stream: streams.first { $0.id == invoice.streamId }?.name, projectId: invoice.projectId,
                                     project: projects.first { $0.id == invoice.projectId }?.title,
                                     issuedOn: invoice.status == "sent" ? today : nil, dueOn: invoice.dueOn, overdueDays: 0, chasedOn: nil,
                                     note: invoice.note, paidOn: nil, setAsideCents: nil))
    }
}
