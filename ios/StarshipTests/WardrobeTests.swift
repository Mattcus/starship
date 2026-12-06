import Foundation
import Testing
@testable import Starship

@MainActor
struct WardrobeTests {
    private func screen(counts: String = #""suggested":1,"tagging":1"#) throws -> WardrobeScreen {
        try APIClient.decoder.decode(WardrobeScreen.self, from: Data("""
        {"stylist":{"id":7,"name":"Sasha","role":"Stylist","seat":"stylist","color":"#D65CF5"},
         "items":[{"id":1,"client_id":"a","name":"Navy wool jumper","photo":"api/v2/wardrobe/photos/x.jpg","layer":"top","layer_label":"Tops",
                   "category":"jumper","category_label":"Jumper","colours":["navy"],"warmth":4,"formality":2,"rain_ok":false,"seasons":[],
                   "comfort":5,"favourite":false,"status":"available","status_label":"Ready to wear","tag_state":"suggested","notes":"",
                   "suggested_by_ai":true},
                  {"id":2,"client_id":"b","name":"New piece","photo":"api/v2/wardrobe/photos/y.jpg","layer":"","layer_label":"Not sorted yet",
                   "category":"","category_label":"","colours":[],"warmth":null,"formality":null,"rain_ok":false,"seasons":[],
                   "comfort":null,"favourite":false,"status":"available","status_label":"Ready to wear","tag_state":"needs_tags","notes":""}],
         "removed":[],"counts":{"total":2,"available":2,"wash":0,"needs_tags":2,\(counts)},"pick":null,"wishlist":[],
         "layers":{"top":"Tops"},"categories":{"top":{"jumper":"Jumper"}},"colours":{"navy":"Navy"},"seasons":{"winter":"Winter"},
         "statuses":{"available":"Ready to wear"}}
        """.utf8))
    }

    @Test func suggestedTagsDecodeAndOpenAsSomethingToAccept() throws {
        let screen = try screen()
        #expect(screen.counts.suggested == 1 && screen.counts.tagging == 1)
        let jumper = screen.items[0]
        #expect(jumper.isSuggested && jumper.isComplete && jumper.suggestedByAi == true && jumper.needsTags)
        #expect(PieceDraft(jumper).suggested)
        #expect(!PieceDraft(screen.items[1]).suggested && !screen.items[1].isComplete)
        // Saving the sheet sends the tags, which the ship takes as accepted; the tile shows it confirmed straight away.
        #expect(PieceDraft(jumper).preview(in: screen, id: 1).tagState == "confirmed")
    }

    @Test func anOlderCachedScreenWithoutTheNewCountsStillOpens() throws {
        let screen = try screen(counts: #""unused":0"#)
        #expect(screen.counts.suggested == nil && screen.items[1].suggestedByAi == nil)
    }

    @Test func acceptingSendsOnlyTheAcceptFlag() throws {
        let body = try JSONSerialization.jsonObject(with: JSONEncoder().encode(WardrobeItemEdit(accept: true))) as? [String: Any]
        #expect(body?.keys.sorted() == ["accept"])
    }
}
