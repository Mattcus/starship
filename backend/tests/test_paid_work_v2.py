"""Phase 2 slice G: paid hours and the timer, invoice drafts from hours, commissions, and freedom milestones."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import bridge_plan, crew_life, paid_work, vault
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (FinancialProfile, IncomeStream, Invoice, NotificationSettings, Project, ProjectTask, ReceivedIncome,
                        ScheduleSettings, WorkLog)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
        session.add(ScheduleSettings())
        session.add(Project(id=7, title="BRX", is_day_job=True, status="active"))
        session.add(Project(id=3, title="Trailer edits", status="active"))
        session.add(Project(id=4, title="Bravado Score", status="active"))
        session.add(ProjectTask(id=30, project_id=3, title="Cut the teaser"))
        session.commit()
        vault.seed(session)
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


def _stream(db, name: str) -> int:
    return db.exec(select(IncomeStream).where(IncomeStream.name == name)).one().id


def test_a_timer_run_offline_logs_hours_at_the_rate_and_counts_on_the_mission(client, db):
    aspect = _stream(db, "Aspect Visuals")
    assert client.put("/api/v2/projects/3/pay", json={"paid_kind": "hourly", "rate_cents": 6500, "stream_id": aspect}).status_code == 200
    start = datetime(2026, 12, 5, 22, 0, tzinfo=timezone.utc)  # 9 am Sunday in Melbourne
    body = {"project_id": 3, "task_id": 30, "started_at": start.isoformat(), "client_id": "T1"}
    screen = client.post("/api/v2/work/start", json=body).json()
    assert screen["work"]["running"]["mission"] == "Cut the teaser"
    client.post("/api/v2/work/start", json=body)  # a resend saves nothing new
    stop = {"client_id": "T1", "ended_at": (start + timedelta(minutes=90)).isoformat()}
    screen = client.post("/api/v2/work/stop", json=stop).json()
    client.post("/api/v2/work/stop", json=stop)
    log = db.exec(select(WorkLog)).one()
    assert (log.minutes, log.rate_cents, log.worked_on) == (90, 6500, date(2026, 12, 6))
    assert screen["work"]["running"] is None
    assert screen["work"]["unbilled"][0]["amount_cents"] == 9750 and screen["work"]["unbilled"][0]["hours"] == "1h 30m"
    assert db.get(ProjectTask, 30).logged_minutes == 90
    # Hours added afterwards, then taken back.
    client.post("/api/v2/work", json={"project_id": 3, "minutes": 60, "worked_on": "2026-12-04", "client_id": "H1"})
    added = db.exec(select(WorkLog).where(WorkLog.client_id == "H1")).one()
    assert client.delete(f"/api/v2/work/{added.id}").status_code == 200
    assert client.delete(f"/api/v2/work/{added.id}").status_code == 200


def test_starting_a_second_timer_stops_the_first(client, db):
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    client.post("/api/v2/work/start", json={"project_id": 3, "started_at": start.isoformat(), "client_id": "A"})
    client.post("/api/v2/work/start", json={"project_id": 4, "started_at": (start + timedelta(minutes=45)).isoformat(), "client_id": "B"})
    first = db.exec(select(WorkLog).where(WorkLog.client_id == "A")).one()
    assert first.minutes == 45 and first.rate_cents is None  # not paid hourly: time, not money
    assert paid_work.running(db).client_id == "B"


def test_unbilled_hours_become_a_draft_and_cancelling_frees_them(client, db):
    aspect = _stream(db, "Aspect Visuals")
    client.put("/api/v2/projects/3/pay", json={"paid_kind": "hourly", "rate_cents": 6000, "stream_id": aspect})
    for day, minutes in (("2026-11-10", 120), ("2026-11-12", 90)):
        client.post("/api/v2/work", json={"project_id": 3, "minutes": minutes, "worked_on": day})
    today = date(2026, 12, 6)
    bill = [row for row in bridge_plan.candidates(db, today) if row["kind"] == "bill"]
    assert bill and bill[0]["title"] == "Bill Trailer edits" and "3h 30m unbilled" in bill[0]["detail"]
    screen = client.post("/api/v2/projects/3/bill").json()
    draft = screen["invoices"][0]
    assert (draft["state"], draft["amount_cents"], draft["kind"], draft["title"]) == ("draft", 21000, "hours", "Trailer edits: 3h 30m")
    assert screen["work"]["unbilled"] == []
    assert client.post("/api/v2/projects/3/bill").status_code == 422
    log = db.exec(select(WorkLog)).first()
    assert client.patch(f"/api/v2/work/{log.id}", json={"minutes": 30}).status_code == 422
    client.patch(f"/api/v2/vault/invoices/{draft['id']}", json={"status": "cancelled"})
    assert client.get("/api/v2/vault").json()["work"]["unbilled"][0]["amount_cents"] == 21000


def test_hours_need_a_stream_before_they_can_be_billed(client, db):
    client.put("/api/v2/projects/3/pay", json={"paid_kind": "hourly", "rate_cents": 6000})
    client.post("/api/v2/work", json={"project_id": 3, "minutes": 60})
    response = client.post("/api/v2/projects/3/bill")
    assert response.status_code == 422 and "income stream" in response.json()["detail"]
    assert client.put("/api/v2/projects/3/pay", json={"stream_id": _stream(db, "Day Job")}).status_code == 422


def test_a_commission_tracks_its_deposit_and_milestones(client, db):
    freelance = _stream(db, "Freelance")
    client.put("/api/v2/projects/4/pay", json={"paid_kind": "commission", "fee_cents": 500000, "stream_id": freelance})
    today = crew_life.local_today(db)
    client.post("/api/v2/projects/4/milestones", json={"title": "Deposit", "amount_cents": 150000, "due_on": today.isoformat(), "client_id": "M1"})
    client.post("/api/v2/projects/4/milestones", json={"title": "Deposit", "amount_cents": 150000, "client_id": "M1"})
    client.post("/api/v2/projects/4/milestones", json={"title": "Final mix", "amount_cents": 200000,
                                                      "due_on": (today + timedelta(days=60)).isoformat()})
    commission = client.get("/api/v2/vault").json()["commissions"][0]
    assert (commission["fee_cents"], commission["planned_cents"], commission["unplanned_cents"]) == (500000, 350000, 150000)
    assert [row["title"] for row in commission["milestones"]] == ["Deposit", "Final mix"]
    send = [row for row in bridge_plan.candidates(db, today) if row["kind"] == "send_invoice"]
    assert len(send) == 1 and send[0]["title"] == "Send invoice: Deposit"
    client.post("/api/v2/suggestions/answer", json={"key": send[0]["key"], "kind": "send_invoice", "response": "done",
                                                    "invoice_id": send[0]["invoice_id"]})
    deposit = db.get(Invoice, send[0]["invoice_id"])
    assert deposit.status == "sent"
    screen = client.post(f"/api/v2/vault/invoices/{deposit.id}/paid", json={}).json()
    assert screen["commissions"][0]["paid_cents"] == 150000
    assert db.exec(select(ReceivedIncome)).one().receipt_type == "milestone"
    detail = client.get("/api/v2/projects/4").json()["pay"]
    assert detail["kind"] == "commission" and detail["commission"]["paid_cents"] == 150000


def test_a_mission_can_be_paid_differently_from_its_project(client, db):
    client.put("/api/v2/missions/30/pay", json={"paid_kind": "hourly", "rate_cents": 9000})
    assert client.put("/api/v2/missions/30/pay", json={"paid_kind": "commission"}).status_code == 422
    detail = client.get("/api/v2/projects/3").json()["pay"]
    assert detail["kind"] == "" and detail["missions"]["30"]["kind"] == "hourly" and detail["missions"]["30"]["rate_cents"] == 9000


def test_freedom_milestones_are_reached_once_and_the_runway_is_counted(client, db):
    profile = db.get(FinancialProfile, 1) or FinancialProfile(id=1)
    profile.replacement_income_target, profile.monthly_expenses = 6000.0, 5800.0
    db.add(profile)
    db.commit()
    today = crew_life.local_today(db)
    aspect = _stream(db, "Aspect Visuals")
    for back in (1, 2, 3):
        month = (today.replace(day=1) - timedelta(days=1 + 31 * (back - 1))).replace(day=10)
        vault.log_payment(db, aspect, 200000, month)
    screen = client.put("/api/v2/vault/freedom", json={"savings_cents": 2900000}).json()
    freedom = screen["freedom"]
    assert (freedom["current_cents"], freedom["percent"], freedom["runway_months"]) == (200000, 33, 5.0)
    assert [row["reached"] for row in freedom["milestones"]] == [True, False, False, False]
    assert freedom["milestones"][0]["first_reached_on"] == today.isoformat()
    assert freedom["next"] == {"percent": 50, "to_go_cents": 100000}
    assert json.loads(db.get(FinancialProfile, 1).freedom_hits) == {"25": today.isoformat()}
    # Clearing the target turns the milestones off; the dates already reached are kept.
    freedom = client.put("/api/v2/vault/freedom", json={"target_cents": None}).json()["freedom"]
    assert freedom["percent"] is None and freedom["milestones"][0]["first_reached_on"] == today.isoformat()


def test_the_bridge_shows_freedom_instead_of_the_income_goal_and_offers_a_timer(client, db):
    from app.models import Goal
    db.add(Goal(title="Earn my living from creative work", tracks="monthly_income", target_value=6000.0))
    db.add(Goal(title="Ship JetLance", tracks="manual"))
    profile = FinancialProfile(id=1, replacement_income_target=6000.0)
    db.add(profile)
    db.commit()
    bridge = client.get("/api/v2/bridge").json()
    assert bridge["freedom"]["target_cents"] == 600000
    assert [goal["title"] for goal in bridge["goals"]] == ["Ship JetLance"]
