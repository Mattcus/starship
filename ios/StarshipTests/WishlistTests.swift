import Foundation
import Testing
@testable import Starship

/// Slice F: the wishlist and gaps, in the shape the ship sends them.
struct WishlistTests {
    @Test func gapsAndWishesDecode() throws {
        let data = Data("""
        {"wishlist":[{"id":3,"client_id":"c1","name":"Warm jumper","link":"https://shop.example/jumper","note":"Merino",
                      "gap_key":"warm_tops","status":"wanted"}],
         "gaps":[{"key":"warm_tops","title":"Only 1 warm top for winter","detail":"At least 3 means one can be in the wash.",
                  "suggestion":"Warm jumper","layer":"top","wishlist_id":3},
                 {"key":"dress_shoes","title":"No dressy shoes","detail":"Nothing to wear with a smart outfit.",
                  "suggestion":"Dress shoes","layer":"shoes","wishlist_id":null}]}
        """.utf8)
        struct Part: Decodable { let wishlist: [WishlistItem]; let gaps: [WardrobeGap] }
        let part = try APIClient.decoder.decode(Part.self, from: data)
        #expect(part.wishlist.first?.url?.host() == "shop.example")
        #expect(part.gaps.map(\.wishlistId) == [3, nil])
    }

    @Test func onlyWebLinksOpen() {
        func wish(_ link: String) -> WishlistItem {
            WishlistItem(id: 1, clientId: "", name: "x", link: link, note: "", gapKey: "", status: "wanted")
        }
        #expect(wish("https://example.com").url != nil)
        #expect(wish("javascript:alert(1)").url == nil)
        #expect(wish("").url == nil)
    }
}
