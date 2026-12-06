"""The Wardrobe's closet catalogue (Phase 3, slice A): plain rules, photos as files, nothing ever deleted."""
import base64
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import backups, crew_seats, rooms, wardrobe
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import CrewMember, Room, WardrobeItem

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("STARSHIP_MEDIA_DIR", str(tmp_path / "media"))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CrewMember(name="Eleanor", role="Project Lead", backend="ollama", model_name="qwen3"))
        session.commit()
        rooms.seed(session)
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def test_seed_opens_the_wardrobe_once_and_seats_the_stylist(db):
    assert wardrobe.seed(db) is True
    room = db.get(Room, "wardrobe")
    assert (room.state, room.setup_status, json.loads(room.modules)) == ("on", "done", ["wardrobe"])
    assert wardrobe.seed(db) is False
    crew_seats.fill(db)
    assert wardrobe.screen(db)["stylist"]["name"] == "Sasha"


def test_seed_leaves_a_room_marcus_switched_off(db):
    room = db.get(Room, "wardrobe")
    room.state = "off"
    db.commit()
    wardrobe.seed(db)
    assert db.get(Room, "wardrobe").state == "off"


def test_add_with_full_tags_is_confirmed_and_resend_is_saved_once(db):
    first = wardrobe.add_item(db, name="Navy jumper", layer="top", category="jumper", colours=["navy"], warmth=4,
                              formality=2, seasons=["autumn", "winter"], client_id="abc")
    again = wardrobe.add_item(db, name="Navy jumper", layer="top", category="jumper", client_id="abc")
    assert first.id == again.id and first.tag_state == "confirmed"
    assert len(db.exec(select(WardrobeItem)).all()) == 1
    row = wardrobe.item_json(first)
    assert row["colours"] == ["navy"] and row["seasons"] == ["autumn", "winter"] and row["category_label"] == "Jumper"


def test_photo_only_item_needs_tags_and_stores_a_file(db):
    item = wardrobe.add_item(db, photo=b64(JPEG))
    assert item.tag_state == "needs_tags" and item.photo.endswith(".jpg")
    assert wardrobe.photo_path(item.photo).read_bytes() == JPEG
    assert wardrobe.item_json(item)["name"] == "New piece"


def test_bad_input_is_refused(db):
    with pytest.raises(ValueError):
        wardrobe.add_item(db)  # no name and no photo
    with pytest.raises(ValueError):
        wardrobe.add_item(db, name="x", photo=b64(b"GIF89a not allowed"))
    with pytest.raises(ValueError):
        wardrobe.add_item(db, name="x", layer="top", category="boots")
    with pytest.raises(ValueError):
        wardrobe.add_item(db, name="x", warmth=9)
    with pytest.raises(ValueError):
        wardrobe.add_item(db, name="x", colours=["chartreuse"])
    assert wardrobe.photo_path("../starship.db") is None


def test_status_changes_and_removing_only_hides(db):
    item = wardrobe.add_item(db, name="White tee", layer="top", category="t_shirt", warmth=1, formality=1)
    wardrobe.edit_item(db, item, {"status": "wash"})
    assert wardrobe.screen(db)["counts"]["wash"] == 1
    wardrobe.edit_item(db, item, {"status": "removed"})
    screen = wardrobe.screen(db)
    assert screen["items"] == [] and screen["removed"] == [{"id": item.id, "name": "White tee"}]
    assert db.get(WardrobeItem, item.id) is not None
    wardrobe.edit_item(db, item, {"status": "available"})
    assert len(wardrobe.screen(db)["items"]) == 1


def test_changing_the_layer_clears_a_kind_that_no_longer_fits(db):
    item = wardrobe.add_item(db, name="Boots", layer="top", category="jumper", warmth=3, formality=2)
    wardrobe.edit_item(db, item, {"layer": "shoes"})
    assert (item.category, item.tag_state) == ("", "needs_tags")
    wardrobe.edit_item(db, item, {"category": "boots"})
    assert item.tag_state == "confirmed"


def test_marking_a_suggested_item_in_the_wash_keeps_it_suggested(db):
    item = wardrobe.add_item(db, name="Jacket", layer="outer", category="jacket", warmth=4, formality=3)
    item.tag_state = "suggested"
    db.commit()
    wardrobe.edit_item(db, item, {"status": "wash"})
    assert item.tag_state == "suggested"
    wardrobe.edit_item(db, item, {"warmth": 5})
    assert item.tag_state == "confirmed"


def test_media_backup_copies_new_photos_only(db, tmp_path, monkeypatch):
    monkeypatch.setattr(backups, "BACKUP_DIR", tmp_path / "backups")
    wardrobe.add_item(db, photo=b64(PNG))
    assert backups.backup_media() == 1
    assert backups.backup_media() == 0
    assert len(list((tmp_path / "backups" / "media" / "wardrobe").iterdir())) == 1


def test_the_api_end_to_end(client, db):
    body = client.post("/api/v2/wardrobe/items", json={"photo": b64(JPEG), "layer": "bottom", "client_id": "p1"}).json()
    item = body["items"][0]
    assert body["counts"] == {"total": 1, "available": 1, "wash": 0, "needs_tags": 1, "suggested": 0, "tagging": 0}
    photo = client.get("/" + item["photo"])
    assert photo.status_code == 200 and photo.content == JPEG
    assert "immutable" in photo.headers["cache-control"]
    edited = client.patch(f"/api/v2/wardrobe/items/{item['id']}", json={"name": "Black jeans", "category": "jeans",
                                                                       "warmth": 3, "formality": 2, "colours": ["black"]}).json()
    assert edited["items"][0]["tag_state"] == "confirmed" and edited["counts"]["needs_tags"] == 0
    new_photo = client.put(f"/api/v2/wardrobe/items/{item['id']}/photo", json={"photo": b64(PNG)}).json()["items"][0]["photo"]
    assert new_photo.endswith(".png") and new_photo != item["photo"]
    assert client.get("/" + item["photo"]).status_code == 200  # the old photo is kept
    assert client.patch(f"/api/v2/wardrobe/items/{item['id']}", json={"layer": "nope"}).status_code == 422
    assert client.patch("/api/v2/wardrobe/items/999", json={"status": "wash"}).status_code == 404


def test_photos_and_the_room_need_a_paired_phone(client):
    assert TestClient(app).get("/api/v2/wardrobe").status_code == 401
    assert TestClient(app).get("/api/v2/wardrobe/photos/abc.jpg").status_code == 401


def test_the_carousel_line(client, db):
    wardrobe.seed(db)
    line = lambda: next(room for room in client.get("/api/v2/carousel").json()["rooms"] if room["key"] == "wardrobe")["glance"]
    assert line()["line"] == "Add your first piece"
    wardrobe.add_item(db, name="Tee", layer="top", category="t_shirt", warmth=1, formality=1)
    wardrobe.add_item(db, photo=b64(JPEG))
    assert line()["line"] == "2 pieces" and line()["detail"] == "1 to tag"
