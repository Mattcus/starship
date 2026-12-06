"""Every room that is on has its crew member, brought aboard automatically and never overwritten (decision D16)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import crew_seats, rooms, scout
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import CrewMember, Room


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CrewMember(name="Eleanor", role="Production and execution director", backend="ollama", model_name="qwen3"))
        session.add(CrewMember(name="Clara", role="Publicist"))
        session.commit()
        rooms.seed(session)
        yield session


def _seated(db, key):
    room = db.get(Room, key)
    return db.get(CrewMember, room.crew_member_id) if room.crew_member_id else None


def test_rooms_that_are_on_get_their_crew_member(db):
    added = crew_seats.fill(db)
    assert sorted(added) == ["Juno", "Nova", "Quinn"]  # Navigation, Shuttle, Vault; Studio already has Eleanor
    nova = _seated(db, "navigation")
    assert (nova.name, nova.role, nova.seat, nova.home_room) == ("Nova", "Navigator", "navigator", "navigation")
    assert nova.backend == "ollama" and nova.model_name == "qwen3"  # same brain as the rest of the crew
    assert _seated(db, "shuttle").role == scout.TITLE
    assert _seated(db, "studio").name == "Eleanor"
    assert _seated(db, "studio").role == "Production and execution director"  # Marcus's own words kept
    assert _seated(db, "gym") is None  # dimmed rooms wait until they are switched on


def test_filling_twice_changes_nothing(db):
    crew_seats.fill(db)
    before = len(db.exec(select(CrewMember)).all())
    assert crew_seats.fill(db) == []
    assert len(db.exec(select(CrewMember)).all()) == before


def test_a_renamed_member_keeps_their_seat(db):
    crew_seats.fill(db)
    juno = _seated(db, "shuttle")
    juno.name = "Atlas"
    db.add(juno)
    db.commit()
    assert crew_seats.fill(db) == []
    assert _seated(db, "shuttle").name == "Atlas"
    assert scout.scout(db).id == juno.id


def test_an_officer_already_aboard_is_seated_not_doubled(db):
    named = scout.hire(db, "Pip")
    db.get(Room, "shuttle").crew_member_id = None
    db.commit()
    crew_seats.fill(db)
    assert _seated(db, "shuttle").id == named.id
    assert len(db.exec(select(CrewMember).where(CrewMember.seat == scout.SEAT)).all()) == 1


def test_switching_a_room_on_brings_its_crew_member_aboard(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    body = client.patch("/api/v2/rooms/gym", json={"state": "on"}).json()
    assert body["crew"]["name"] == "Rafe" and body["crew"]["role"] == "Coach"
    crew = client.get("/api/v2/crew").json()
    assert "Rafe" in {row["member"]["name"] for row in crew if row["member"]}


def test_every_seeded_seat_has_a_default():
    assert {room.seat for room in rooms.ROOMS if room.seat} <= set(crew_seats.SEATS)
