"""The iPhone widget: its own key, a small summary, and a script with the address and key filled in."""
import json
import subprocess

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import widget
from app.api import common
from app.main import app
from app.models import Project, ProjectTask


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    return TestClient(app)


def test_widget_needs_its_own_key_and_a_new_key_replaces_the_old(db, client, monkeypatch):
    project = Project(title="Bravado Score", status="active", priority="high")
    db.add(project)
    db.commit()
    db.add(ProjectTask(project_id=project.id, title="Score V1"))
    db.commit()
    assert client.get("/api/widget").status_code == 401

    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    monkeypatch.setattr(widget, "phone_address", lambda origin: "https://mac.example.ts.net")
    made = client.post("/api/widget/key").json()
    key = made["script"].split('const KEY = "')[1].split('"')[0]
    assert key.startswith("sw_") and made["address"] == "https://mac.example.ts.net"
    assert 'const STARSHIP = "https://mac.example.ts.net";' in made["script"]

    data = client.get("/api/widget", headers={"Authorization": f"Bearer {key}"}).json()
    assert data["objective"]["title"] == "Score V1" and data["objective"]["quest"] == "Bravado Score"
    assert data["objective"]["steps_total"] == 0
    assert set(data) == {"objective", "up_next", "missions", "free_minutes_today", "money", "crew", "now", "suggestion", "waiting", "updated_at"}
    assert set(data["money"]) >= {"this_month_cents", "target_cents", "year_cents", "bars"} and len(data["money"]["bars"]) == 12
    assert data["crew"] == {"count": 0, "names": []}
    assert client.get("/api/widget/status").json()["last_used_at"]

    client.post("/api/widget/key")
    assert client.get("/api/widget", headers={"Authorization": f"Bearer {key}"}).status_code == 401
    client.delete("/api/widget/key")
    assert client.get("/api/widget/status").json()["enabled"] is False


def test_phone_address_prefers_the_tailscale_name(monkeypatch):
    assert widget.phone_address("https://mac.tail.ts.net/") == "https://mac.tail.ts.net"
    found = subprocess.CompletedProcess([], 0, stdout=json.dumps({"Self": {"DNSName": "marcuss-mac-mini.tail.ts.net."}}))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: found)
    assert widget.phone_address("http://127.0.0.1:8080/") == "https://marcuss-mac-mini.tail.ts.net"
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: (_ for _ in ()).throw(OSError()))
    assert widget.phone_address("http://127.0.0.1:8080/") == "http://127.0.0.1:8080"


def test_widget_lists_next_missions_across_quests_with_their_quest(db, client, monkeypatch):
    bravado = Project(title="Bravado Score", status="active", priority="high", quest_active=True)
    jetlance = Project(title="JetLance", status="active")
    db.add_all([bravado, jetlance])
    db.commit()
    for title in ("Score V1", "Score V2", "Final Mix", "Stems"):
        db.add(ProjectTask(project_id=bravado.id, title=title))
    db.add(ProjectTask(project_id=jetlance.id, title="Brigandine model", status="in_progress"))
    db.commit()
    data = widget.summary(db)
    assert data["objective"]["title"] == "Score V1" and data["objective"]["quest"] == "Bravado Score"
    listed = [(row["title"], row["quest"]) for row in data["missions"]]
    # The objective isn't repeated, no quest takes more than two places before others get one, and each carries its quest.
    assert ("Score V1", "Bravado Score") not in listed
    assert listed[:3] == [("Score V2", "Bravado Score"), ("Final Mix", "Bravado Score"), ("Brigandine model", "JetLance")]
