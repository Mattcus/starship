import Foundation
import Testing
@testable import Starship

@MainActor
struct VaultTests {
    private func screen() throws -> VaultScreen {
        try APIClient.decoder.decode(VaultScreen.self, from: Data(#"""
        {"today":"2026-12-06","officer":{"id":3,"name":"Quinn","role":"Quartermaster","seat":"quartermaster","color":"#F5D65C"},
         "summary":{"this_month_cents":52000,"average_cents":30000,"expected_monthly_cents":0,"not_set":2,"day_job_monthly_cents":null,
                    "owed_cents":80000,"overdue_cents":80000},
         "streams":[{"id":1,"name":"Day Job","kind":"salary","kind_label":"Salary","track":"day_job","expected_monthly_cents":null,"rate_cents":null,
                     "note":"BRX salary","status":"active","position":0,"logs_payments":false,"this_month_cents":0,"year_cents":0,"last_received_on":null},
                    {"id":2,"name":"Aspect Visuals","kind":"hourly","kind_label":"Hourly","track":"creative","expected_monthly_cents":null,"rate_cents":6500,
                     "note":"","status":"active","position":1,"logs_payments":true,"this_month_cents":52000,"year_cents":52000,"last_received_on":"2026-12-04"},
                    {"id":3,"name":"Freelance","kind":"commission","kind_label":"Commission","track":"creative","expected_monthly_cents":null,"rate_cents":null,
                     "note":"","status":"active","position":2,"logs_payments":true,"this_month_cents":0,"year_cents":0,"last_received_on":null}],
         "removed":[],
         "invoices":[{"id":5,"title":"Trailer edit","amount_cents":80000,"status":"sent","state":"overdue","stream_id":3,"stream":"Freelance",
                      "project_id":null,"project":null,"issued_on":"2026-11-01","due_on":"2026-11-26","overdue_days":10,"chased_on":null,"note":"",
                      "paid_on":null,"set_aside_cents":24000}],
         "paid_invoices":[],
         "payments":[{"id":9,"amount_cents":52000,"received_on":"2026-12-04","kind":"payment","kind_label":"Payment","note":"",
                      "stream_id":2,"stream":"Aspect Visuals","project_id":null,"project":null,"set_aside_cents":15600,"from_invoice":false}],
         "tax":{"percent":30,"since":"2026-07-01","received_cents":52000,"set_aside_cents":15600},
         "projects":[{"id":3,"title":"Bravado Score"}],"kinds":{},"receipt_kinds":{}}
        """#.utf8))
    }

    @Test func theVaultDecodesAndOnlyOutsideStreamsTakePayments() throws {
        let screen = try screen()
        #expect(screen.officer?.name == "Quinn" && screen.tax.percent == 30)
        #expect(screen.payable.map(\.id) == [2, 3])
        #expect(Vault.expected(screen.streams[0]) == "Not set yet")
        #expect(Vault.when(screen.invoices[0], today: screen.today) == "10 days overdue")
        #expect(Vault.day("2026-12-05", today: screen.today) == "Yesterday")
    }

    @Test func amountsParseAndPrintTheWayMarcusTypesThem() {
        #expect(Vault.cents(from: "1,200") == 120000)
        #expect(Vault.cents(from: "$85.50") == 8550)
        #expect(Vault.cents(from: "") == nil && Vault.cents(from: "lots") == nil)
        #expect(Vault.text(8550) == "85.50" && Vault.text(120000) == "1200" && Vault.text(nil) == "")
    }

    @Test func fillingInAStreamUpdatesWhatsExpected() throws {
        var screen = try screen()
        screen.apply(StreamEdit(expectedMonthlyCents: 150000), to: 2)
        #expect(screen.summary.expectedMonthlyCents == 150000 && screen.summary.notSet == 1)
        screen.apply(StreamEdit(expectedMonthlyCents: 599100), to: 1)
        #expect(screen.summary.dayJobMonthlyCents == 599100 && screen.summary.expectedMonthlyCents == 150000)
        screen.apply(StreamEdit(status: "removed"), to: 3)
        #expect(screen.removed.map(\.name) == ["Freelance"] && screen.summary.notSet == 0)
        screen.adding(NewPayment(streamId: 2, amountCents: 10000, receivedOn: "2026-12-06"), localId: -1)
        #expect(screen.payments.first?.setAsideCents == 3000 && screen.summary.thisMonthCents == 62000)
    }

    @Test func clearingSendsExplicitNulls() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = .sortedKeys
        let stream = String(decoding: try encoder.encode(StreamEdit(clearExpected: true)), as: UTF8.self)
        #expect(stream == #"{"expected_monthly_cents":null}"#)
        let tax = String(decoding: try encoder.encode(TaxBody(percent: nil)), as: UTF8.self)
        #expect(tax == #"{"percent":null}"#)
        let invoice = String(decoding: try encoder.encode(InvoiceEdit(clearDue: true)), as: UTF8.self)
        #expect(invoice == #"{"due_on":null}"#)
    }
}
