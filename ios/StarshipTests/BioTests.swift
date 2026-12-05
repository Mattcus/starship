import Foundation
import Testing
@testable import Starship

@MainActor
struct BioTests {
    @Test func theLibraryDecodes() throws {
        let library = try APIClient.decoder.decode(BioLibrary.self, from: Data(#"""
        {"profile":{"name":"Marcus Galic","bio":"Composer","skills":"","portfolio_links":"https://x.example","tone_preferences":"Warm"},
         "credits":[{"id":3,"title":"Bravado score","role":"Composer","kind":"game","organisation":"","year":2025,"link":"","notes":"","use_in_pitches":false}]}
        """#.utf8))
        #expect(library.profile.portfolioLinks == "https://x.example" && library.credits.first?.useInPitches == false)
        #expect(CreditWords.subtitle(library.credits[0]) == "Composer · 2025" && CreditWords.kind("game") == "Game")
    }

    @Test func aCreditAlwaysSendsItsYearSoClearingWorks() throws {
        var credit = NewCredit()
        credit.title = "Short film"
        let body = try #require(String(data: try {
            let encoder = JSONEncoder()
            encoder.keyEncodingStrategy = .convertToSnakeCase
            return try encoder.encode(credit)
        }(), encoding: .utf8))
        #expect(body.contains(#""year":null"#) && body.contains(#""use_in_pitches":true"#) && body.contains("client_id"))
    }

    @Test func onlyChangedProfileFieldsAreSent() {
        var before = BioProfile()
        before.bio = "Old"
        var after = before
        after.tonePreferences = "Warm"
        #expect(BioChange.between(before, after) == BioChange(tonePreferences: "Warm"))
        #expect(BioChange.between(before, before).isEmpty)
    }

    @Test func addingShowsNewestFirstAndDraftsReadBothKinds() throws {
        let library = BioLibrary(profile: BioProfile(), credits: [CreditRow(id: 1, title: "Old", year: 2019, useInPitches: true)])
        var new = NewCredit()
        new.title = "New"
        new.year = 2026
        #expect(library.adding(new, localId: -2).credits.map(\.title) == ["New", "Old"])
        var item = try APIClient.decoder.decode(OpportunityDetail.self, from: Data(#"{"id":1,"title":"Grant","phone_stage":"drafting","pitch_draft":"  "}"#.utf8))
        #expect(DraftKind.pitch.text(in: item) == nil)
        DraftKind.coverLetter.set("Dear panel", in: &item)
        #expect(DraftKind.coverLetter.text(in: item) == "Dear panel" && DraftKind.coverLetter.rawValue == "cover_letter")
    }
}
