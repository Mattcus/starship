"""Phase 0 section B: rooms and tracks, device pairing, and the iPhone app's /api/v2 screens."""
import importlib.util
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, crew_life, rooms, runtime
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (CalendarEvent, CalendarRole, CrewMember, Device, Goal, Invoice, Nudge, Opportunity, Project,
                        ProjectTask, Room)

TODAY = date(2026, 12, 5)
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    devices._pair_failures.clear()
    return TestClient(app)


def add(db, row):
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def pair(client, password="open-sesame", name="Marcus's iPhone"):
    return client.post("/api/v2/devices/pair", json={"password": password, "name": name})


@pytest.fixture
def auth(client):
    token = pair(client).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def ship(db):
    """A small ship: the three crew, a creative quest, the day job, a goal, an event and an opportunity."""
    for name in ("Eleanor", "Clara", "Maya"):
        add(db, CrewMember(name=name, color="#123456"))
    jet = add(db, Project(title="JetLance", status="active", quest_active=True, quest_type="main"))
    brx = add(db, Project(title="BRX", status="active", is_day_job=True))
    add(db, ProjectTask(project_id=jet.id, title="Fix the jump", due_date=TODAY - timedelta(days=1)))
    add(db, ProjectTask(project_id=jet.id, title="Trailer"))
    add(db, ProjectTask(project_id=brx.id, title="Timesheet"))
    add(db, Goal(title="Earn from creative work", area="financial"))
    add(db, CalendarRole(calendar_name="BRX", role="day_job"))
    start = datetime(2026, 12, 5, 1, 0, tzinfo=timezone.utc)  # noon in Melbourne
    add(db, CalendarEvent(external_key="a", uid="a", calendar_name="BRX", title="Shift", start_at=start, end_at=start + timedelta(hours=1)))
    add(db, CalendarEvent(external_key="b", uid="b", calendar_name="Personal", title="Dinner", start_at=start + timedelta(days=1),
                          end_at=start + timedelta(days=1, hours=1)))
    add(db, Opportunity(title="Game fund", pipeline_stage="new", opportunity_fit_score=80))
    rooms.seed(db)
    return {"jet": jet, "brx": brx}


# ---------------------------------------------------------------- seeding

def test_seed_adds_thirteen_rooms_in_order_and_seats_the_crew(db, ship):
    rows = db.exec(select(Room).order_by(Room.position)).all()
    assert [row.key for row in rows] == list(rooms.ROOM_KEYS)
    assert len(rows) == 13 and rows[0].key == "bridge" and rows[0].crew_seat is None
    eleanor = db.exec(select(CrewMember).where(CrewMember.name == "Eleanor")).one()
    maya = db.exec(select(CrewMember).where(CrewMember.name == "Maya")).one()
    assert (eleanor.seat, eleanor.home_room, eleanor.roams) == ("project_lead", "studio", False)
    assert (maya.seat, maya.home_room, maya.roams) == ("wellbeing_officer", "observatory", True)
    assert db.get(Room, "studio").crew_member_id == eleanor.id
    assert db.get(Room, "observatory").crew_member_id == maya.id
    assert db.get(Room, "gym").crew_member_id is None


def test_seed_never_overwrites(db, ship):
    studio = db.get(Room, "studio")
    studio.name, studio.state = "The Workshop", "off"
    db.add(studio)
    eleanor = db.exec(select(CrewMember).where(CrewMember.name == "Eleanor")).one()
    eleanor.seat = "navigator"
    db.add(eleanor)
    db.commit()
    assert rooms.seed(db) == {"rooms_added": [], "crew_seated": 0}
    assert (db.get(Room, "studio").name, db.get(Room, "studio").state) == ("The Workshop", "off")
    assert db.exec(select(CrewMember).where(CrewMember.name == "Eleanor")).one().seat == "navigator"


# ---------------------------------------------------------------- backfill

def test_backfill_dry_run_counts_and_writes_nothing(db, ship):
    report = rooms.backfill(db, dry_run=True)
    assert report["project"]["by_room_track"] == {"studio/creative": 1, "vault/day_job": 1}
    assert report["projecttask"]["by_room_track"] == {"studio/creative": 2, "vault/day_job": 1}
    assert report["goal"]["by_room_track"] == {"vault/life": 1}
    assert report["calendarevent"]["by_room_track"] == {"navigation/day_job": 1, "navigation/life": 1}
    assert report["opportunity"]["by_room_track"] == {"shuttle/creative": 1}
    db.expire_all()
    assert all(project.room == "" for project in db.exec(select(Project)).all())
    assert all(task.room == "" for task in db.exec(select(ProjectTask)).all())


def test_backfill_applies_once_and_keeps_placed_records(db, ship):
    nudge = add(db, Nudge(title="Hi", message="Hello", room="observatory", track="life"))
    report = rooms.backfill(db, dry_run=False)
    assert report["nudge"] == {"total": 1, "already_placed": 1, "to_place": 0, "by_room_track": {}}
    db.expire_all()
    assert (db.get(Project, ship["brx"].id).room, db.get(Project, ship["brx"].id).track) == ("vault", "day_job")
    timesheet = db.exec(select(ProjectTask).where(ProjectTask.title == "Timesheet")).one()
    assert (timesheet.room, timesheet.track) == ("vault", "day_job")
    assert db.get(Nudge, nudge.id).room == "observatory"
    again = rooms.backfill(db, dry_run=False)
    assert all(row["to_place"] == 0 for row in again.values())


def test_tasks_follow_a_project_moved_by_hand(db, ship):
    jet = db.get(Project, ship["jet"].id)
    jet.room, jet.track = "library", "life"
    db.add(jet)
    db.commit()
    rooms.backfill(db, dry_run=False)
    assert {task.room for task in db.exec(select(ProjectTask).where(ProjectTask.project_id == jet.id)).all()} == {"library"}


def test_money_takes_its_project_track(db, ship):
    invoice = add(db, Invoice(project_id=ship["brx"].id, title="Overtime", amount_cents=1000))
    assert rooms.Placer(db).derive(invoice) == ("vault", "day_job")
    invoice.project_id = ship["jet"].id
    assert rooms.Placer(db).derive(invoice) == ("vault", "creative")


@pytest.mark.parametrize("area,room", [("career", "studio"), ("creative", "studio"), ("money", "vault"), ("income", "vault"),
                                       ("health", "gym"), ("family", "quarters"), ("wellbeing", "observatory"), ("other", "bridge")])
def test_goal_rooms(db, area, room):
    assert rooms.Placer(db).derive(Goal(title="g", area=area))[0] == room


def test_backfill_script_dry_run_leaves_the_file_untouched(tmp_path):
    import subprocess
    import sys
    path = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE project (id INTEGER PRIMARY KEY, title VARCHAR NOT NULL, is_day_job BOOLEAN NOT NULL DEFAULT 0)")
        connection.exec_driver_sql("INSERT INTO project (title, is_day_job) VALUES ('JetLance', 0)")
    before = path.read_bytes()
    result = subprocess.run([sys.executable, str(BACKEND / "scripts" / "backfill_rooms.py"), "--db", str(path), "--dry-run"],
                            capture_output=True, text=True, cwd=BACKEND)
    assert result.returncode == 0, result.stderr
    assert "DRY RUN: nothing written." in result.stdout
    assert "studio/creative: 1" in result.stdout
    assert path.read_bytes() == before


# ---------------------------------------------------------------- migration

OLD_SCHEMA = (
    "CREATE TABLE crewmember (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL, role VARCHAR NOT NULL DEFAULT 'Crew member')",
    "CREATE TABLE project (id INTEGER PRIMARY KEY, title VARCHAR(160) NOT NULL, tags VARCHAR NOT NULL DEFAULT '', is_day_job BOOLEAN NOT NULL DEFAULT 0)",
    "CREATE TABLE projecttask (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES project(id), title VARCHAR(240) NOT NULL, source VARCHAR NOT NULL DEFAULT 'user')",
    "CREATE TABLE calendarevent (id INTEGER PRIMARY KEY, external_key VARCHAR NOT NULL, title VARCHAR NOT NULL)",
)


def _run_0017(engine):
    spec = importlib.util.spec_from_file_location("m0017", BACKEND / "migrations" / "versions" / "0017_rooms_and_tracks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()


def test_migration_is_additive_and_keeps_old_rows(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        for statement in OLD_SCHEMA:
            connection.exec_driver_sql(statement)
        connection.exec_driver_sql("INSERT INTO crewmember (name, role) VALUES ('Eleanor', 'Execution')")
        connection.exec_driver_sql("INSERT INTO project (title, tags, is_day_job) VALUES ('JetLance', 'game,steam', 0)")
        connection.exec_driver_sql("INSERT INTO projecttask (project_id, title, source) VALUES (1, 'Fix the jump', 'crew')")
        connection.exec_driver_sql("INSERT INTO calendarevent (external_key, title) VALUES ('k', 'Shift')")
    _run_0017(engine)
    _run_0017(engine)  # safe to run twice, e.g. after the server's own startup added the columns
    columns = {table: {c["name"] for c in inspect(engine).get_columns(table)} for table in ("project", "projecttask", "crewmember")}
    assert {"room", "track", "tags", "source", "owner", "sharing"} <= columns["project"]
    assert {"seat", "home_room", "roams", "avatar_spec", "avatar_upload"} <= columns["crewmember"]
    assert {"room", "device"} <= set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title, tags, room, track, owner, sharing, source FROM project")).one() == \
            ("JetLance", "game,steam", "", "life", "marcus", "private", "manual")
        assert connection.execute(text("SELECT title, source FROM projecttask")).one() == ("Fix the jump", "crew")
        assert connection.execute(text("SELECT source FROM calendarevent")).scalar() == "calendar"
        assert connection.execute(text("SELECT name, role, seat, roams FROM crewmember")).one() == ("Eleanor", "Execution", "", 0)


def test_startup_column_adder_keeps_old_rows(tmp_path, monkeypatch):
    from app import db as db_module
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        for statement in OLD_SCHEMA:
            connection.exec_driver_sql(statement)
        connection.exec_driver_sql("INSERT INTO project (title, tags, is_day_job) VALUES ('JetLance', 'game', 1)")
    monkeypatch.setattr(db_module, "engine", engine)
    added = db_module.add_missing_columns()
    assert "project.room" in added and "crewmember.seat" in added
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title, tags, is_day_job, room, track FROM project")).one() == ("JetLance", "game", 1, "", "life")


# ---------------------------------------------------------------- pairing and devices

def test_v2_needs_a_device_token(client, ship):
    assert client.get("/api/v2/carousel").status_code == 401
    assert client.get("/api/v2/carousel", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_pairing_gives_a_token_and_stores_only_its_hash(client, db):
    response = pair(client)
    assert response.status_code == 201
    token = response.json()["token"]
    device = db.exec(select(Device)).one()
    assert device.name == "Marcus's iPhone" and device.token_hash != token and token not in device.token_hash
    assert client.get("/api/v2/devices", headers={"Authorization": f"Bearer {token}"}).json()[0]["this_device"] is True


def test_pairing_rejects_a_wrong_password_and_rate_limits(client):
    for _ in range(devices.PAIR_MAX_FAILURES):
        assert pair(client, password="wrong").status_code == 401
    assert pair(client).status_code == 429  # even the right password waits out the window


def test_pairing_needs_a_server_password_outside_preview(client, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "")
    monkeypatch.setattr(runtime, "preview_mode", lambda: False)
    assert pair(client, password="").status_code == 503
    monkeypatch.setattr(runtime, "preview_mode", lambda: True)
    assert pair(client, password="").status_code == 201


def test_revoked_device_is_locked_out(client, auth, db):
    other = pair(client, name="Old phone").json()
    assert client.delete(f"/api/v2/devices/{other['device']['id']}", headers=auth).status_code == 204
    assert client.get("/api/v2/devices", headers={"Authorization": f"Bearer {other['token']}"}).status_code == 401
    listed = client.get("/api/v2/devices", headers=auth).json()
    assert {row["name"]: row["revoked"] for row in listed} == {"Marcus's iPhone": False, "Old phone": True}
    assert client.delete("/api/v2/devices/999", headers=auth).status_code == 404


def test_device_token_does_not_open_the_web_app(client, auth, monkeypatch):
    assert client.get("/api/projects", headers=auth).status_code == 401  # cookie sessions only, as before


# ---------------------------------------------------------------- screens

@pytest.fixture
def no_ai(monkeypatch):
    async def refuse(*args, **kwargs):
        raise AssertionError("A /api/v2 screen called the AI.")
    monkeypatch.setattr(ai, "complete", refuse)


def test_carousel(client, auth, ship, no_ai):
    body = client.get("/api/v2/carousel", headers=auth).json()
    by_key = {row["key"]: row for row in body["rooms"]}
    assert [row["key"] for row in body["rooms"]] == list(rooms.ROOM_KEYS)
    assert by_key["studio"]["crew"]["name"] == "Eleanor" and by_key["studio"]["state"] == "on"
    assert by_key["studio"]["glance"]["badge"] == 1  # "Fix the jump" is overdue; the day job's mission doesn't count
    shuttle = by_key["shuttle"]["glance"]
    assert (shuttle["line"], shuttle["detail"], shuttle["badge"]) == ("1 new opportunity", "Top: Game fund", 1)
    assert [row["value"] for row in shuttle["highlights"]] == ["Game fund"]
    studio = by_key["studio"]["glance"]["highlights"]
    assert [row["value"] for row in studio if row["label"] == "Quest"] == ["JetLance"]
    assert studio[-1] == {"label": "Overdue", "value": "1 mission", "symbol": "exclamationmark.triangle.fill", "progress": None, "cents": None}
    assert [row["label"] for row in by_key["vault"]["glance"]["highlights"]][:2] == ["This month", "Monthly average"]
    assert by_key["vault"]["glance"]["highlights"][0]["cents"] == 0
    assert by_key["gym"]["glance"]["highlights"] == []
    assert by_key["navigation"]["glance"]["highlights"][-1]["value"] == "Dinner"  # tomorrow fills a quiet day
    assert all(len(row["glance"]["highlights"]) <= 3 for row in body["rooms"])
    assert body["now"]["mode"] in {"work", "event", "routine", "rest", "soon", "free"}
    assert by_key["navigation"]["glance"]["line"] == "1 event today"
    assert by_key["gym"]["state"] == "dimmed" and by_key["gym"]["glance"]["line"] == "Set up your training plan"
    assert by_key["vault"]["glance"]["line"] == "$0 in this month"
    assert by_key["bridge"]["crew"] is None


def test_bridge(client, auth, ship, no_ai):
    body = client.get("/api/v2/bridge", headers=auth).json()
    assert body["date"] == TODAY.isoformat()
    assert {"now", "free_minutes_today", "commitments", "goals", "crew_notes", "crew_activity", "approvals_pending"} <= body.keys()
    assert body["goals"][0]["title"] == "Earn from creative work"


def test_room_modules(client, auth, ship, no_ai):
    studio = client.get("/api/v2/rooms/studio", headers=auth).json()
    modules = {module["id"]: module["data"] for module in studio["modules"]}
    assert [quest["title"] for quest in modules["quests"]] == ["JetLance"]
    assert [mission["title"] for mission in modules["missions"]] == ["Fix the jump", "Trailer"]
    navigation = {m["id"]: m["data"] for m in client.get("/api/v2/rooms/navigation", headers=auth).json()["modules"]}
    assert [e["title"] for e in navigation["events"]["today"]] == ["Shift"]
    assert [e["title"] for e in navigation["events"]["tomorrow"]] == ["Dinner"]
    assert navigation["events"]["today"][0]["track"] == "day_job"
    assert navigation["events"]["today"][0]["start_at"].endswith("+00:00")
    vault = client.get("/api/v2/rooms/vault", headers=auth).json()["modules"][0]
    assert vault["id"] == "money_tally" and "months" in vault["data"]
    shuttle = client.get("/api/v2/rooms/shuttle", headers=auth).json()["modules"][0]
    assert [row["title"] for row in shuttle["data"]] == ["Game fund"]
    gym = client.get("/api/v2/rooms/gym", headers=auth).json()["modules"]
    assert gym == [{"id": "setup", "data": {"title": "Set up this room", "detail": "Coming soon"}}]
    bridge = client.get("/api/v2/rooms/bridge", headers=auth).json()["modules"][0]
    assert bridge["id"] == "bridge" and "now" in bridge["data"]
    assert client.get("/api/v2/rooms/attic", headers=auth).status_code == 404


def test_edit_room(client, auth, ship, db):
    response = client.patch("/api/v2/rooms/gym", headers=auth, json={"name": "Training", "state": "on", "position": 1})
    assert response.status_code == 200 and response.json()["name"] == "Training"
    order = [row.key for row in db.exec(select(Room).order_by(Room.position)).all()]
    assert order[:3] == ["bridge", "gym", "navigation"] and len(order) == 13
    assert sorted(row.position for row in db.exec(select(Room)).all()) == list(range(13))
    client.patch("/api/v2/rooms/navigation", headers=auth, json={"position": 99})
    assert [row.key for row in db.exec(select(Room).order_by(Room.position)).all()][-1] == "navigation"
    client.patch("/api/v2/rooms/studio", headers=auth, json={"position": 0})  # nobody displaces the Bridge
    assert [row.key for row in db.exec(select(Room).order_by(Room.position)).all()][:2] == ["bridge", "studio"]
    assert client.patch("/api/v2/rooms/gym", headers=auth, json={"state": "sideways"}).status_code == 422
    assert client.patch("/api/v2/rooms/bridge", headers=auth, json={"state": "off"}).status_code == 422
    assert client.patch("/api/v2/rooms/bridge", headers=auth, json={"position": 3}).status_code == 422
    assert client.patch("/api/v2/rooms/attic", headers=auth, json={"state": "on"}).status_code == 404


def test_tick_mission_is_safe_to_repeat(client, auth, ship, db):
    task = db.exec(select(ProjectTask).where(ProjectTask.title == "Trailer")).one()
    first = client.post(f"/api/v2/tasks/{task.id}/done", headers=auth)
    assert first.status_code == 200 and first.json()["status"] == "done"
    second = client.post(f"/api/v2/tasks/{task.id}/done", headers=auth)
    assert second.json() == first.json()
    db.expire_all()
    assert db.get(Project, ship["jet"].id).progress == 50  # progress recalculated, as in the web app
    assert client.post("/api/v2/tasks/999/done", headers=auth).status_code == 404
