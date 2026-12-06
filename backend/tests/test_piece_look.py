"""How a piece is drawn on Marcus's figure: the kind's usual look plus only what he (or the Stylist) changed."""
import json

from app import wardrobe, wardrobe_tagging
from tests.test_wardrobe import b64, client, db, JPEG  # noqa: F401 (fixtures)


def test_each_kind_has_a_usual_look(db):
    defaults = wardrobe.look_defaults()
    assert defaults["top"]["t_shirt"]["sleeves"] == "short"
    assert defaults["top"]["shirt"]["neck"] == "collar"
    assert defaults["bottom"]["shorts"]["length"] == "short"
    assert defaults["outer"]["coat"]["length"] == "long"
    assert defaults["outer"]["blazer"]["neck"] == "lapel"
    item = wardrobe.add_item(db, name="Tee", layer="top", category="t_shirt")
    assert wardrobe.item_json(item)["look"] == {"sleeves": "short", "neck": "crew", "fit": "regular", "length": "regular",
                                                "pattern": "plain"}
    assert wardrobe.item_json(item)["look_own"] == {}


def test_only_what_differs_is_kept(db):
    item = wardrobe.add_item(db, name="Tee", layer="top", category="t_shirt",
                             look={"sleeves": "short", "fit": "loose", "shade": "#2a3858", "pattern": "stripes"})
    assert json.loads(item.look) == {"fit": "loose", "pattern": "stripes", "shade": "#2A3858"}
    shown = wardrobe.item_json(item)["look"]
    assert (shown["sleeves"], shown["fit"], shown["shade"]) == ("short", "loose", "#2A3858")


def test_changing_the_kind_drops_choices_that_are_now_usual(db):
    item = wardrobe.add_item(db, name="Top", layer="top", category="t_shirt", look={"sleeves": "long"})
    wardrobe.edit_item(db, item, {"category": "long_sleeve"})
    assert json.loads(item.look) == {}
    assert wardrobe.item_json(item)["look"]["sleeves"] == "long"


def test_the_phone_can_set_and_clear_the_look(client, db):
    made = client.post("/api/v2/wardrobe/items", json={"name": "Shirt", "layer": "top", "category": "shirt",
                                                        "look": {"sleeves": "short"}, "client_id": "a"}).json()
    item_id = made["items"][0]["id"]
    piece = db.get(wardrobe.WardrobeItem, item_id)
    assert json.loads(piece.look) == {"sleeves": "short"}
    assert client.patch(f"/api/v2/wardrobe/items/{item_id}", json={"look": {"neck": "turtle"}}).status_code == 200
    db.refresh(piece)
    assert json.loads(piece.look) == {"neck": "turtle"}
    assert client.patch(f"/api/v2/wardrobe/items/{item_id}", json={"look": {"neck": "zip"}}).status_code == 422
    assert client.patch(f"/api/v2/wardrobe/items/{item_id}", json={"look": {"shade": "blue"}}).status_code == 422
    screen = client.get("/api/v2/wardrobe").json()
    assert screen["look_options"]["neck"]["turtle"] == "High neck"
    assert "sleeves" in screen["look_keys"]["top"] and screen["look_keys"]["shoes"] == ["pattern"]


def test_the_stylist_suggests_a_look_with_the_tags(db):
    item = wardrobe.add_item(db, photo=b64(JPEG))
    filled = wardrobe_tagging.apply_suggestion(db, item, {
        "name": "navy hoodie", "layer": "top", "category": "hoodie", "colours": ["navy"], "warmth": 3, "formality": 1,
        "look": {"sleeves": "long", "neck": "hood", "fit": "slim", "shade": "#222B44", "pattern": "argyle"}}, "claude")
    assert filled
    assert json.loads(item.look) == {"fit": "slim", "shade": "#222B44"}  # hood is usual for a hoodie; argyle isn't a choice


def test_a_look_alone_is_not_a_suggestion(db):
    item = wardrobe.add_item(db, name="Tee", layer="top", category="t_shirt", colours=["white"], warmth=1, formality=2)
    item.tag_state = "needs_tags"
    filled = wardrobe_tagging.apply_suggestion(db, item, {"look": {"fit": "loose"}}, "claude")
    assert not filled and json.loads(item.look) == {}


def test_a_broken_stored_look_still_draws(db):
    item = wardrobe.add_item(db, name="Tee", layer="top", category="t_shirt")
    item.look = "not json"
    assert wardrobe.item_json(item)["look"]["sleeves"] == "short"
