import Contacts
import Foundation
import Testing
@testable import Starship

@MainActor
struct ContactTests {
    @Test func theBookAndOnePersonDecode() throws {
        let book = try APIClient.decoder.decode(ContactBook.self, from: Data(#"""
        {"contacts":[{"id":1,"name":"Priya Shah","organisation":"Film Vic","role":"Producer","field":"film","kind":"client",
          "last_contacted":"2026-12-01T03:00:00+00:00","opportunities":2,"from_apple":true}]}
        """#.utf8))
        #expect(book.contacts.first?.fromApple == true && book.contacts.first?.opportunities == 2)
        let person = try APIClient.decoder.decode(ContactDetail.self, from: Data(#"""
        {"id":1,"name":"Priya","links":["https://x.example"],"opportunity_list":[{"id":5,"title":"Grant","phone_stage":"sent","stage_label":"Sent"}]}
        """#.utf8))
        #expect(person.opportunityList?.first?.stageLabel == "Sent" && person.links == ["https://x.example"])
    }

    @Test func onlyChangedFieldsAreSent() {
        var before = NewContact()
        before.name = "Ana"
        before.role = "Producer"
        var after = before
        after.notes = "Met at the jam"
        let change = ContactDetailView.changes(from: before, to: after)
        #expect(change == ContactEdit(notes: "Met at the jam"))
    }

    @Test func wordsAndRoutes() {
        let now = ServerDate.parse("2026-12-09T05:00:00Z")!
        #expect(ContactWords.lastInTouch(nil) == "Not in touch yet")
        #expect(ContactWords.lastInTouch("2026-12-09T01:00:00Z", now: now) == "In touch today")
        #expect(ContactWords.lastInTouch("2026-11-18T01:00:00Z", now: now).hasPrefix("Last in touch"))
        #expect(ContactWords.subtitle(organisation: "Film Vic", role: "") == "Film Vic")
        #expect(ContactRoute.id(from: ContactRoute.value(8)) == 8 && ContactRoute.id(from: "contacts") == nil)
        #expect(Initials.letters("Hank M. Zakroff") == "HZ" && Initials.letters("Film Vic") == "FV" && Initials.letters("Cher") == "C")
    }

    @Test func anAppleContactBecomesAStarshipOneOnce() throws {
        let apple = CNMutableContact()
        apple.givenName = "Sam"
        apple.familyName = "Lee"
        apple.organizationName = "Studio X"
        apple.jobTitle = "Art director"
        apple.emailAddresses = [CNLabeledValue(label: CNLabelWork, value: "sam@example.com" as NSString)]
        let person = try #require(AppleContactPicker.Coordinator.person(apple))
        #expect(person.name == "Sam Lee" && person.organisation == "Studio X" && person.role == "Art director")
        #expect(person.email == "sam@example.com" && person.clientId == "apple:\(apple.identifier)")
        let company = CNMutableContact()
        company.organizationName = "Film Vic"
        #expect(AppleContactPicker.Coordinator.person(company)?.name == "Film Vic")
        #expect(AppleContactPicker.Coordinator.person(CNMutableContact()) == nil)
    }

    @Test func addingShowsAtOnceAndSorted() {
        let book = ContactBook(contacts: [ContactRow(id: 1, name: "Zed")])
        var new = NewContact()
        new.name = "Amy"
        let added = book.adding(new, localId: -3)
        #expect(added.contacts.map(\.name) == ["Amy", "Zed"])
        #expect(added.adding(new, localId: -4).contacts.count == 2)  // the same person isn't shown twice
    }
}
