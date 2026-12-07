import Foundation
import Testing
@testable import Starship

struct SpendingTests {
    static let json = """
    {"month": "2026-12", "label": "December 2026", "out_cents": 1350, "in_cents": 250000, "transfers_cents": -12000,
     "categories": [{"name": "Eating out", "cents": 900, "count": 2, "share": 0.667}, {"name": "Groceries", "cents": 450, "count": 1, "share": 0.333}],
     "transactions": [
       {"id": 1, "posted_on": "2026-12-02", "amount_cents": -450, "description": "CAFE GRIND", "merchant": "cafe grind", "category": "Eating out", "category_by": "rule"},
       {"id": 2, "posted_on": "2026-12-02", "amount_cents": -450, "description": "CAFE GRIND", "merchant": "cafe grind", "category": "Eating out", "category_by": "rule"},
       {"id": 3, "posted_on": "2026-12-01", "amount_cents": -450, "description": "COLES", "merchant": "coles", "category": "Groceries", "category_by": "you"},
       {"id": 4, "posted_on": "2026-12-03", "amount_cents": -12000, "description": "Transfer", "merchant": "transfer", "category": "Transfers", "category_by": "rule"}],
     "months": ["2026-12", "2026-11"], "category_names": ["Groceries", "Eating out", "Fun", "Other"],
     "last_import": {"at": "2026-12-08T09:00:00+00:00", "file_name": "dec.csv", "added": 4, "first_on": "2026-12-01", "last_on": "2026-12-03"}}
    """

    func screen() throws -> SpendingScreen {
        try APIClient.decoder.decode(SpendingScreen.self, from: Data(Self.json.utf8))
    }

    @Test func decodes() throws {
        let screen = try screen()
        #expect(screen.categories.first?.name == "Eating out" && screen.transactions.count == 4)
        #expect(screen.lastImport?.fileName == "dec.csv")
    }

    @Test func correctingTeachesEveryRuleSetLineFromThatMerchant() throws {
        var screen = try screen()
        screen.recategorise(1, to: "Fun", teach: true)
        #expect(screen.transactions.filter { $0.merchant == "cafe grind" }.allSatisfy { $0.category == "Fun" })
        #expect(screen.transactions[0].categoryBy == "you" && screen.transactions[1].categoryBy == "rule")
        #expect(screen.categories.map(\.name) == ["Fun", "Groceries"])
        #expect(screen.outCents == 1350)  // transfers stay out
    }

    @Test func justThisOnceLeavesTheOthers() throws {
        var screen = try screen()
        screen.recategorise(1, to: "Fun", teach: false)
        #expect(screen.transactions[1].category == "Eating out")
        #expect(Set(screen.categories.map(\.name)) == ["Fun", "Eating out", "Groceries"])
    }

    @Test func monthsStepThroughWhatsThere() throws {
        let screen = try screen()
        #expect(screen.neighbour(-1) == "2026-11")
        #expect(screen.neighbour(1) == nil)
    }

    @Test func amounts() {
        #expect(Spending.signed(-450) == "−" + Vault.money(450))
        #expect(Spending.signed(250000).hasPrefix("+"))
        #expect(Spending.symbol("Groceries") == "cart" && Spending.symbol("Something new") == "tag")
    }
}
