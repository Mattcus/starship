"""Slice G: a crew member's look, saved from the phone's avatar builder and shown wherever the crew appear."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import CrewMember, NotificationSettings, Room, ScheduleSettings


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
        session.add(ScheduleSettings())
        session.add(CrewMember(id=1, name="Clara", role="Studio lead", color="#E7B43C", home_room="studio"))
        session.add(Room(key="studio", name="Studio", crew_member_id=1))
        session.commit()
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


def test_a_saved_look_keeps_known_parts_and_shows_in_the_crew_list(client, db):
    look = {"skin": "s3", "hair": "bob", "hair_color": "auburn", "eyewear": "round", "mood": "ignored"}
    for _ in range(2):  # resent from the offline queue: same result
        saved = client.put("/api/v2/crew/1/look", json={"spec": look})
    assert saved.status_code == 200
    assert saved.json()["avatar_spec"] == {"skin": "s3", "hair": "bob", "hair_color": "auburn", "eyewear": "round"}
    clara = next(row for row in client.get("/api/v2/crew").json() if row["key"] == "1")
    assert clara["member"]["avatar_spec"]["hair"] == "bob"


def test_a_bad_look_is_refused_and_nothing_changes(client, db):
    assert client.put("/api/v2/crew/1/look", json={"spec": {"hair": "<script>"}}).status_code == 422
    assert client.put("/api/v2/crew/1/look", json={"spec": {"hair": 3}}).status_code == 422
    assert client.put("/api/v2/crew/99/look", json={"spec": {}}).status_code == 404
    assert db.get(CrewMember, 1).avatar_spec == "{}"


def test_the_room_carries_its_crew_members_look(client):
    client.put("/api/v2/crew/1/look", json={"spec": {"hair": "afro", "headwear": "headset"}})
    room = client.get("/api/v2/rooms/studio").json()
    crew = room.get("crew") or room.get("room", {}).get("crew")
    assert crew["avatar_spec"] == {"hair": "afro", "headwear": "headset"}


def test_any_crew_member_can_be_renamed_from_their_look_screen(client, db):
    for _ in range(2):  # resent from the offline queue: same result
        saved = client.put("/api/v2/crew/1/name", json={"name": "  Clementine "})
        assert saved.status_code == 200
    assert saved.json()["name"] == "Clementine"
    assert db.get(CrewMember, 1).name == "Clementine"
    names = [row["member"]["name"] for row in client.get("/api/v2/crew").json() if row["member"]]
    assert names == ["Clementine"]
    assert client.put("/api/v2/crew/1/name", json={"name": "   "}).status_code == 422
    assert client.put("/api/v2/crew/99/name", json={"name": "Nobody"}).status_code == 404
