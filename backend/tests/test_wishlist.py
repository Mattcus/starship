"""Slice F: the Wardrobe's gaps (rules only) and the wishlist (no prices, no buying)."""
from app import outfits, wardrobe_gaps
from app.models import WishlistItem
from tests.test_outfits import closet, piece  # noqa: F401  (shared fixtures)
from tests.test_wardrobe import client, db  # noqa: F401


def keys(db):
    return [gap["key"] for gap in wardrobe_gaps.gaps(db)]


def test_a_full_closet_has_few_gaps(db, closet):
    # The example closet has a raincoat, dress shoes, boots, smart pieces and light tees, but only one warm top.
    assert keys(db) == ["warm_tops"]
    [gap] = wardrobe_gaps.gaps(db)
    assert gap["title"] == "Only 1 warm top for winter" and gap["suggestion"] == "Warm jumper" and gap["wishlist_id"] is None


def test_a_thin_closet_shows_what_it_misses(db):
    for name in ("Tee", "Polo", "Hoodie"):
        piece(db, name, "top", "t_shirt", 2, 2)
    piece(db, "Jeans", "bottom", "jeans", 3, 2)
    piece(db, "Sneakers", "shoes", "sneakers", 2, 2)
    assert keys(db) == ["outer", "rain_outer", "warm_tops", "light_tops", "smart_top", "smart_bottom", "dress_shoes", "rain_shoes", "bottoms"]


def test_no_gaps_until_the_closet_has_a_start(db):
    piece(db, "Tee", "top", "t_shirt", 1, 2)
    assert wardrobe_gaps.gaps(db) == []


def test_untagged_pieces_dont_fill_gaps(db, closet):
    raincoat = closet["raincoat"]
    raincoat.tag_state = "suggested"
    db.add(raincoat)
    db.commit()
    assert "rain_outer" in keys(db)


def test_a_gap_on_the_wishlist_says_so_and_not_now_hides_it(db, closet):
    row = wardrobe_gaps.add(db, name="Warm jumper", gap_key="warm_tops")
    assert wardrobe_gaps.gaps(db)[0]["wishlist_id"] == row.id
    wardrobe_gaps.hide(db, "warm_tops")
    assert keys(db) == []


def test_the_wishlist_keeps_everything(db):
    first = wardrobe_gaps.add(db, name="Navy chinos", link="example.com/chinos", note="Size 32", client_id="c1")
    assert first.link == "https://example.com/chinos"
    assert wardrobe_gaps.add(db, name="Navy chinos", client_id="c1").id == first.id  # a resend
    wardrobe_gaps.add(db, name="Boots")
    wardrobe_gaps.edit(db, first.id, status="got")
    assert [row["name"] for row in wardrobe_gaps.wishlist(db)] == ["Boots"]
    assert db.get(WishlistItem, first.id).status == "got"  # kept, just not on the list
    for bad in (dict(name=""), dict(name="Hat", link="javascript:alert(1)"), dict(name="Hat", link="ftp://x")):
        try:
            wardrobe_gaps.add(db, **bad)
            assert False, f"should refuse {bad}"
        except ValueError:
            pass


def test_the_stylist_sees_gaps_and_the_wishlist(db, closet):
    wardrobe_gaps.add(db, name="Linen shirt")
    context = outfits.chat_context(db)
    assert "Gaps in the closet" in context and "Only 1 warm top for winter" in context
    assert "Wishlist: Linen shirt" in context


def test_the_api(client, db, closet):
    screen = client.get("/api/v2/wardrobe").json()
    assert [gap["key"] for gap in screen["gaps"]] == ["warm_tops"] and screen["wishlist"] == []
    screen = client.post("/api/v2/wardrobe/wishlist", json={"name": "Warm jumper", "gap_key": "warm_tops", "client_id": "w1"}).json()
    [wish] = screen["wishlist"]
    assert screen["gaps"][0]["wishlist_id"] == wish["id"]
    assert client.post("/api/v2/wardrobe/wishlist", json={"name": "Hat", "link": "javascript:x"}).status_code == 422
    screen = client.patch(f"/api/v2/wardrobe/wishlist/{wish['id']}", json={"note": "Merino", "link": "shop.example/jumper"}).json()
    assert screen["wishlist"][0]["note"] == "Merino" and screen["wishlist"][0]["link"] == "https://shop.example/jumper"
    assert client.patch(f"/api/v2/wardrobe/wishlist/{wish['id']}", json={"status": "bought"}).status_code == 422
    assert client.patch(f"/api/v2/wardrobe/wishlist/{wish['id']}", json={"status": "removed"}).json()["wishlist"] == []
    assert client.patch("/api/v2/wardrobe/wishlist/999", json={"status": "got"}).status_code == 404
    assert client.post("/api/v2/wardrobe/gaps/warm_tops/hide").json()["gaps"] == []
