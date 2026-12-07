import Foundation

/// Spending by category from imported bank statements (catch-up slice D). Money is integer cents; negative is money out.
nonisolated struct SpendingScreen: Codable, Hashable, Sendable {
    var month: String
    var label: String
    var outCents: Int
    var inCents: Int
    var transfersCents: Int
    var categories: [SpendCategory]
    var transactions: [BankLine]
    var months: [String]
    var categoryNames: [String]
    var lastImport: LastImport?

    nonisolated struct LastImport: Codable, Hashable, Sendable {
        var at: Date
        var fileName: String
        var added: Int
        var firstOn: String?
        var lastOn: String?
    }

    /// Change one line's category, and (when teaching) every rule-set line from the same merchant, the way the ship will.
    mutating func recategorise(_ id: Int, to category: String, teach: Bool) {
        guard let index = transactions.firstIndex(where: { $0.id == id }) else { return }
        let merchant = transactions[index].merchant
        transactions[index].category = category
        transactions[index].categoryBy = "you"
        if teach, !merchant.isEmpty {
            for i in transactions.indices where transactions[i].merchant == merchant && transactions[i].categoryBy == "rule" {
                transactions[i].category = category
            }
        }
        regroup()
    }

    /// Rebuild the category totals from the lines (money out, transfers left out), biggest first.
    mutating func regroup() {
        let spent = transactions.filter { $0.amountCents < 0 && $0.category != "Transfers" }
        let total = -spent.reduce(0) { $0 + $1.amountCents }
        let grouped = Dictionary(grouping: spent, by: \.category)
        categories = grouped.map { name, lines in
            let cents = -lines.reduce(0) { $0 + $1.amountCents }
            return SpendCategory(name: name, cents: cents, count: lines.count, share: total > 0 ? Double(cents) / Double(total) : 0)
        }
        .sorted { $0.cents > $1.cents }
        outCents = total
    }

    /// "2026-12" → the month before or after, if there's data there.
    func neighbour(_ step: Int) -> String? {
        guard let index = months.firstIndex(of: month) else { return months.first }
        let next = index - step  // months are newest first
        return months.indices.contains(next) ? months[next] : nil
    }
}

nonisolated struct SpendCategory: Codable, Hashable, Sendable, Identifiable {
    var name: String
    var cents: Int
    var count: Int
    var share: Double
    var id: String { name }
}

nonisolated struct BankLine: Codable, Hashable, Sendable, Identifiable {
    var id: Int
    var postedOn: String
    var amountCents: Int
    var description: String
    var merchant: String
    var category: String
    var categoryBy: String
}

/// What the ship made of a statement before anything is saved.
nonisolated struct StatementPreview: Codable, Hashable, Sendable {
    var needsMapping: Bool
    var layout: String
    var mapping: StatementMapping?
    var columns: [StatementColumn]
    var newCount: Int
    var alreadyIn: Int
    var unreadable: Int
    var firstOn: String?
    var lastOn: String?
    var outCents: Int
    var inCents: Int
    var lines: [PreviewLine]

    nonisolated struct PreviewLine: Codable, Hashable, Sendable {
        var postedOn: String
        var amountCents: Int
        var description: String
        var category: String
        var duplicate: Bool
    }
}

nonisolated struct StatementColumn: Codable, Hashable, Sendable, Identifiable {
    var index: Int
    var name: String
    var sample: String
    var hasHeader: Bool
    var id: Int { index }
}

/// Which column is which, when the layout isn't one the ship knows.
nonisolated struct StatementMapping: Codable, Hashable, Sendable {
    var date: Int
    var description: Int
    var amount: Int?
    var debit: Int?
    var credit: Int?
    var hasHeader: Bool
}

nonisolated struct StatementUpload: Codable, Hashable, Sendable {
    var csv: String
    var mapping: StatementMapping?
    var fileName: String
    var account: String = ""
}

nonisolated struct StatementSaved: Codable, Hashable, Sendable {
    var added: Int
    var alreadyIn: Int
    var spending: SpendingScreen
}

nonisolated struct CategoryChange: Codable, Hashable, Sendable {
    var category: String
    var teach: Bool
}

extension VaultRoute {
    static let spending = "vault:spending"
}

enum Spending {
    /// "2026-12-07" → "Mon 7 Dec".
    static func day(_ key: String) -> String {
        let parts = key.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3, let date = Calendar.current.date(from: DateComponents(year: parts[0], month: parts[1], day: parts[2])) else { return key }
        return date.formatted(.dateTime.weekday(.abbreviated).day().month(.abbreviated))
    }

    static func signed(_ cents: Int) -> String {
        cents < 0 ? "−" + Vault.money(-cents) : "+" + Vault.money(cents)
    }

    static let symbols: [String: String] = [
        "Groceries": "cart", "Eating out": "fork.knife", "Transport": "tram", "Fuel": "fuelpump", "Bills": "bolt",
        "Subscriptions": "repeat", "Shopping": "bag", "Health": "cross.case", "Home": "house", "Kids": "figure.and.child.holdinghands",
        "Fun": "gamecontroller", "Gifts": "gift", "Travel": "airplane", "Fees": "building.columns", "Transfers": "arrow.left.arrow.right",
        "Income": "arrow.down.circle", "Other": "questionmark.circle",
    ]

    static func symbol(_ category: String) -> String { symbols[category] ?? "tag" }
}
