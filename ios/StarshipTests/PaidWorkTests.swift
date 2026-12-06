import Foundation
import Testing
@testable import Starship

@MainActor
struct PaidWorkTests {
    private func encoded<T: Encodable>(_ value: T) throws -> String {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = .sortedKeys
        return String(decoding: try encoder.encode(value), as: UTF8.self)
    }

    @Test func theVaultDecodesPaidWorkCommissionsAndFreedom() throws {
        let screen = try APIClient.decoder.decode(VaultScreen.self, from: Data(#"""
        {"today":"2026-12-06","officer":null,
         "summary":{"this_month_cents":0,"average_cents":200000,"expected_monthly_cents":0,"not_set":4,"day_job_monthly_cents":null,"owed_cents":0,"overdue_cents":0},
         "streams":[],"removed":[],"invoices":[],"paid_invoices":[],"payments":[],
         "tax":{"percent":null,"since":"2026-07-01","received_cents":0,"set_aside_cents":null},"projects":[],
         "work":{"running":{"id":4,"project_id":3,"project":"Trailer edits","task_id":30,"mission":"Cut the teaser","minutes":0,
                            "worked_on":"2026-12-06","started_at":"2026-12-05T22:00:00+00:00","running":true,"rate_cents":null,
                            "amount_cents":null,"billed":false,"note":"","client_id":"T1"},
                 "week_minutes":90,"unbilled":[{"project_id":3,"project":"Trailer edits","minutes":210,"hours":"3h 30m","amount_cents":21000,
                                                "since":"2026-11-10","stream_id":2,"logs":2}],
                 "recent":[],"paid_projects":[{"id":3,"title":"Trailer edits","kind":"hourly","rate_cents":6000}]},
         "commissions":[{"project_id":4,"title":"Bravado Score","kind":"commission","fee_cents":500000,"stream_id":3,"stream":"Freelance",
                         "paid_cents":150000,"planned_cents":350000,"unplanned_cents":150000,"milestones":[]}],
         "freedom":{"target_cents":600000,"current_cents":200000,"percent":33,"months":[],
                    "milestones":[{"percent":25,"cents":150000,"reached":true,"first_reached_on":"2026-12-06"},
                                  {"percent":50,"cents":300000,"reached":false,"first_reached_on":null},
                                  {"percent":75,"cents":450000,"reached":false,"first_reached_on":null},
                                  {"percent":100,"cents":600000,"reached":false,"first_reached_on":null}],
                    "next":{"percent":50,"to_go_cents":100000},"savings_cents":2900000,"monthly_expenses_cents":580000,"runway_months":5.0}}
        """#.utf8))
        #expect(screen.work?.running?.mission == "Cut the teaser" && screen.work?.unbilled.first?.amountCents == 21000)
        #expect(screen.commissions?.first?.unplannedCents == 150000)
        let freedom = try #require(screen.freedom)
        #expect(freedom.uncelebrated([])?.percent == 25)
        #expect(freedom.uncelebrated([25]) == nil)
        #expect(PaidWork.runway(freedom.runwayMonths ?? 0) == "5 months")
    }

    @Test func hoursAndTheClockReadNaturally() {
        #expect(PaidWork.hours(45) == "45 min" && PaidWork.hours(60) == "1h" && PaidWork.hours(90) == "1h 30m")
        #expect(PaidWork.clock(3727) == "1:02:07")
        #expect(PaidWork.runway(0.5) == "2 weeks")
        #expect(PaidWork.summary(kind: "hourly", rateCents: 6500, feeCents: nil, stream: "Aspect Visuals") == "$65 an hour · Aspect Visuals")
        #expect(PaidWork.summary(kind: "", rateCents: nil, feeCents: nil, stream: nil) == "Not paid")
    }

    @Test func payAndFreedomSendExplicitNulls() throws {
        let off = PayDraft(kind: "", rateCents: 6500).body
        #expect(try encoded(off) == #"{"fee_cents":null,"paid_kind":"","rate_cents":null,"stream_id":null}"#)
        var hourly = PayDraft(kind: "hourly", streamId: 2)
        hourly.rate = "65"
        #expect(try encoded(hourly.body) == #"{"fee_cents":null,"paid_kind":"hourly","rate_cents":6500,"stream_id":2}"#)
        #expect(try encoded(FreedomBody(savingsCents: .some(2900000))) == #"{"savings_cents":2900000}"#)
        #expect(try encoded(FreedomBody(targetCents: .some(nil))) == #"{"target_cents":null}"#)
    }

    @Test func aBridgeItemCanStartTheTimer() throws {
        let item = try APIClient.decoder.decode(NowItem.self, from: Data(#"""
        {"kind":"mission","label":"Now","title":"Cut the teaser","quest":"Trailer edits","detail":"","mission_id":30,"quest_id":3,"timer":true}
        """#.utf8))
        #expect(item.timer == true && item.questId == 3)
    }
}
