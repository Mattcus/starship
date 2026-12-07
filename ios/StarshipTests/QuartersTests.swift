import Foundation
import Testing
@testable import Starship

/// The Quarters (Phase 5, slice A): life admin and the pressing list.
struct QuartersTests {
    // Made by the server's own rules (quarters.screen) on 7 Dec 2026.
    static let screenJSON = #"""
    {"date": "2026-12-07", "pressing": [{"key": "admin-1", "section": "admin", "kind": "renewal", "id": 1, "title": "Car rego", "person": "Car", "due": "2026-12-27", "when": "In 20 days (27 Dec)", "overdue": false, "starts": "2026-11-27"}], "admin": [{"id": 1, "client_id": "c1", "kind": "renewal", "title": "Car rego", "person": "Car", "due": "2026-12-27", "due_time": "", "warn_days": 30, "repeat_months": 12, "place": "", "kept_at": "", "cost_cents": 91500, "notes": "", "status": "open", "done_on": null, "when": "In 20 days (27 Dec)", "pressing": true}, {"id": 2, "client_id": "c2", "kind": "document", "title": "Passports", "person": "", "due": null, "due_time": "", "warn_days": 0, "repeat_months": 0, "place": "", "kept_at": "Top drawer", "cost_cents": null, "notes": "", "status": "open", "done_on": null, "when": "", "pressing": false}], "kinds": [{"key": "renewal", "label": "Renewals", "warn_days": 30}, {"key": "appointment", "label": "Appointments", "warn_days": 2}, {"key": "enrolment", "label": "Enrolments", "warn_days": 21}, {"key": "document", "label": "Documents", "warn_days": 0}], "generated_at": "2026-12-06T22:00:00+00:00"}
    """#

    static var today: Date { QuartersDay.date("2026-12-07")! }

    @Test func screenDecodes() throws {
        let screen = try APIClient.decoder.decode(QuartersScreen.self, from: Data(Self.screenJSON.utf8))
        #expect(screen.pressing.map(\.title) == ["Car rego"])
        #expect(screen.admin.first?.costCents == 91500 && screen.admin.first?.repeatMonths == 12)
        #expect(screen.admin.last?.due == nil && screen.admin.last?.keptAt == "Top drawer")
        #expect(screen.kinds.map(\.key) == ["renewal", "appointment", "enrolment", "document"])
    }

    @Test func pressingMatchesTheServerRule() throws {
        let screen = try APIClient.decoder.decode(QuartersScreen.self, from: Data(Self.screenJSON.utf8))
        #expect(QuartersDay.pressing(screen.admin[0], today: Self.today))
        #expect(!QuartersDay.pressing(screen.admin[1], today: Self.today))  // a document never presses
        var dentist = AdminRecord.blank(kind: "appointment", warnDays: 2)
        dentist.due = "2026-12-12"
        #expect(!QuartersDay.pressing(dentist, today: Self.today))
        dentist.due = "2026-12-09"
        #expect(QuartersDay.pressing(dentist, today: Self.today))
        #expect(QuartersDay.gap("2026-12-05", today: Self.today) == -2)
    }

    @Test func doneRollsARenewalPastToday() {
        #expect(QuartersDay.rolled("2026-12-04", months: 12, today: Self.today) == "2027-12-04")
        #expect(QuartersDay.rolled("2026-12-27", months: 12, today: Self.today) == "2027-12-27")
        #expect(QuartersDay.rolled("2026-06-07", months: 3, today: Self.today) == "2027-03-07")
    }

    @Test func aRecordEncodesTheWayTheShipReadsIt() throws {
        var row = AdminRecord.blank(kind: "appointment", warnDays: 2)
        row.title = "  Dentist "
        row.dueTime = "14:30"
        let data = try #require(AppModel.encode(row.body))
        let json = try #require(JSONSerialization.jsonObject(with: data) as? [String: Any])
        #expect(json["title"] as? String == "Dentist")
        #expect(json["due_time"] as? String == "14:30" && json["warn_days"] as? Int == 2)
        #expect(json["client_id"] as? String == row.clientId)
        #expect(AdminEditorView.repeatLabel(24) == "Every 2 years" && AdminEditorView.warnLabel(30) == "A month before")
    }
}
