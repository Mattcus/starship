"""Phase 2 slice B: the contact book on the phone. Every write safe to resend."""
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import calendar_service, crew_life
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import Contact, NotificationSettings, Opportunity, ScheduleSettings


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: date(2026, 12, 9))
    monkeypatch.setattr(calendar_service, "working_hours", lambda: {"timezone": "Australia/Melbourne", "start": "09:00", "end": "21:00"})
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
        session.add(ScheduleSettings())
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


def test_adding_is_saved_once_and_apple_contacts_are_marked(client, db):
    body = {"name": "Priya Shah", "organisation": "Film Vic", "contact_type": "client", "client_id": "c-1"}
    first = client.post("/api/v2/contacts", json=body)
    assert first.status_code == 201 and client.post("/api/v2/contacts", json=body).json()["id"] == first.json()["id"]
    apple = {"name": "Sam Lee", "email": "sam@example.com", "client_id": "apple:ABC-123", "links": ["https://sam.example"]}
    sam = client.post("/api/v2/contacts", json=apple).json()
    assert sam["from_apple"] and sam["links"] == ["https://sam.example"]
    assert client.post("/api/v2/contacts", json={**apple, "name": "Changed"}).json()["name"] == "Sam Lee"  # brought in again: no copy
    assert len(db.exec(select(Contact)).all()) == 2
    assert db.get(Contact, sam["id"]).source == "import:apple"
    names = [row["name"] for row in client.get("/api/v2/contacts").json()["contacts"]]
    assert names == ["Priya Shah", "Sam Lee"]
    assert client.post("/api/v2/contacts", json={"name": "X", "contact_type": "enemy"}).status_code == 422


def test_edit_and_contacted_today(client, db):
    person = client.post("/api/v2/contacts", json={"name": "Ana"}).json()
    edited = client.patch(f"/api/v2/contacts/{person['id']}", json={"role": "Producer", "notes": "Met at the jam"}).json()
    assert edited["role"] == "Producer" and edited["notes"] == "Met at the jam" and edited["name"] == "Ana"
    when = datetime(2026, 12, 8, 23, 0, tzinfo=timezone.utc)
    marked = client.post(f"/api/v2/contacts/{person['id']}/contacted", json={"at": when.isoformat()}).json()
    assert marked["last_contacted"].startswith("2026-12-08T23:00") and marked["relationship_status"] == "in_touch"
    assert client.patch("/api/v2/contacts/999", json={"role": "x"}).status_code == 404


def test_linking_a_contact_to_an_opportunity(client, db):
    person = client.post("/api/v2/contacts", json={"name": "Priya", "organisation": "Film Vic"}).json()
    item = Opportunity(title="Grant", pipeline_stage="applied")
    db.add(item)
    db.commit()
    linked = client.put(f"/api/v2/shuttle/opportunities/{item.id}/contact", json={"contact_id": person["id"]}).json()
    assert linked["contact"]["name"] == "Priya" and linked["organisation"] == "Film Vic"
    detail = client.get(f"/api/v2/contacts/{person['id']}").json()
    assert detail["opportunities"] == 1 and detail["opportunity_list"][0] == {"id": item.id, "title": "Grant", "phone_stage": "sent", "stage_label": "Sent"}
    assert client.get("/api/v2/contacts").json()["contacts"][0]["opportunities"] == 1
    unlinked = client.put(f"/api/v2/shuttle/opportunities/{item.id}/contact", json={"contact_id": None}).json()
    assert unlinked["contact"] is None
