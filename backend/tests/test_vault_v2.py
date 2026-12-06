"""Phase 2 slice F: the Vault. Income streams Marcus fills in himself, payments, invoices, chases and the tax set-aside."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import bridge_plan, crew_life, money_view, quests, vault
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (CrewMember, IncomeStream, Invoice, NotificationSettings, Project, ReceivedIncome, Room, ScheduleSettings)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
        session.add(ScheduleSettings())
        session.add(CrewMember(id=3, name="Quinn", role="Quartermaster", seat="quartermaster", home_room="vault"))
        session.add(Room(key="vault", name="Vault", crew_seat="quartermaster", crew_member_id=3, modules='["money_tally"]'))
        session.add(Project(id=7, title="BRX", is_day_job=True, status="active"))
        session.add(Project(id=3, title="Bravado Score", status="active"))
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


def _stream(db, name: str) -> IncomeStream:
    return db.exec(select(IncomeStream).where(IncomeStream.name == name)).one()


def test_the_starting_streams_arrive_once_with_no_amounts(client, db):
    names = [row.name for row in vault.streams(db)]
    assert names == ["Day Job", "Aspect Visuals", "Freelance", "Flammington Studios", "Games and creative earnings"]
    day_job = _stream(db, "Day Job")
    assert (day_job.kind, day_job.track, day_job.project_id, day_job.note) == ("salary", "day_job", 7, "BRX salary")
    assert all(row.expected_monthly_cents is None and row.rate_cents is None for row in vault.streams(db))
    assert vault.seed(db) == []
    screen = client.get("/api/v2/vault").json()
    assert screen["officer"]["name"] == "Quinn"
    assert screen["summary"]["not_set"] == 4 and screen["summary"]["expected_monthly_cents"] == 0
    assert screen["summary"]["day_job_monthly_cents"] is None
    assert [row["logs_payments"] for row in screen["streams"]] == [False, True, True, True, True]
    assert [row["title"] for row in screen["projects"]] == ["Bravado Score"]


def test_streams_can_be_filled_in_changed_reordered_and_removed_even_the_day_job(client, db):
    aspect = _stream(db, "Aspect Visuals")
    screen = client.patch(f"/api/v2/vault/streams/{aspect.id}", json={"expected_monthly_cents": 120000, "rate_cents": 6500}).json()
    row = next(item for item in screen["streams"] if item["id"] == aspect.id)
    assert (row["expected_monthly_cents"], row["rate_cents"]) == (120000, 6500)
    assert screen["summary"]["expected_monthly_cents"] == 120000 and screen["summary"]["not_set"] == 3
    # Sending null puts it back to "not set yet".
    client.patch(f"/api/v2/vault/streams/{aspect.id}", json={"expected_monthly_cents": None})
    assert db.get(IncomeStream, aspect.id).expected_monthly_cents is None and db.get(IncomeStream, aspect.id).rate_cents == 6500

    day_job = _stream(db, "Day Job")
    client.patch(f"/api/v2/vault/streams/{day_job.id}", json={"expected_monthly_cents": 599100, "name": "BRX"})
    screen = client.patch(f"/api/v2/vault/streams/{day_job.id}", json={"status": "removed"}).json()
    assert screen["removed"] == [{"id": day_job.id, "name": "BRX"}]
    assert screen["summary"]["day_job_monthly_cents"] is None
    assert db.get(Project, 7).title == "BRX"  # the real day-job project is never renamed by the Vault
    client.patch(f"/api/v2/vault/streams/{day_job.id}", json={"status": "active"})
    assert client.get("/api/v2/vault").json()["summary"]["day_job_monthly_cents"] == 599100

    added = client.post("/api/v2/vault/streams", json={"name": "Teaching", "kind": "hourly", "client_id": "s-1"})
    assert added.status_code == 201
    again = client.post("/api/v2/vault/streams", json={"name": "Teaching", "kind": "hourly", "client_id": "s-1"}).json()
    assert [row["name"] for row in again["streams"]].count("Teaching") == 1
    teaching = _stream(db, "Teaching")
    client.put("/api/v2/vault/streams/order", json={"ids": [teaching.id, aspect.id]})
    assert [row.name for row in vault.streams(db)][:3] == ["Teaching", "Aspect Visuals", "BRX"]
    assert client.patch(f"/api/v2/vault/streams/{aspect.id}", json={"kind": "lottery"}).status_code == 422
    assert client.patch("/api/v2/vault/streams/999", json={"name": "x"}).status_code == 404


def test_a_payment_logs_against_a_stream_feeds_the_tally_and_shows_the_tax_to_put_aside(client, db):
    today = crew_life.local_today(db)
    aspect = _stream(db, "Aspect Visuals")
    client.put("/api/v2/vault/tax", json={"percent": 30})
    body = {"stream_id": aspect.id, "amount_cents": 52000, "received_on": today.isoformat(), "note": "Week 1", "client_id": "p-1"}
    assert client.post("/api/v2/vault/payments", json=body).status_code == 201
    screen = client.post("/api/v2/vault/payments", json=body).json()  # a resend from the offline queue
    assert len(screen["payments"]) == 1
    payment = screen["payments"][0]
    assert (payment["stream"], payment["project"], payment["set_aside_cents"]) == ("Aspect Visuals", None, 15600)
    assert screen["tax"]["set_aside_cents"] == 15600 and screen["tax"]["percent"] == 30
    assert screen["summary"]["this_month_cents"] == 52000
    assert next(row for row in screen["streams"] if row["id"] == aspect.id)["this_month_cents"] == 52000
    # Kept against a quiet home project: archived, in the Vault, never in the Studio or the objective.
    holder = db.get(Project, db.get(IncomeStream, aspect.id).project_id)
    assert (holder.title, holder.status, holder.room, holder.tags) == ("Aspect Visuals", "archived", "vault", "income-stream")
    assert holder.id not in {row.id for row in quests.active_quests(quests.Log(db))}
    assert money_view.tally(db)["this_month_cents"] == 52000

    # A payment for a real project, then a second one for the same stream reuses the home project.
    client.post("/api/v2/vault/payments", json={"stream_id": aspect.id, "amount_cents": 1000, "project_id": 3})
    client.post("/api/v2/vault/payments", json={"stream_id": aspect.id, "amount_cents": 2000})
    assert len(db.exec(select(Project).where(Project.tags == "income-stream")).all()) == 1
    assert {row["project"] for row in client.get("/api/v2/vault").json()["payments"]} == {None, "Bravado Score"}
    # Renaming the stream renames its home project.
    client.patch(f"/api/v2/vault/streams/{aspect.id}", json={"name": "Aspect Visuals hours"})
    assert db.get(Project, holder.id).title == "Aspect Visuals hours"

    # The day job's salary isn't logged here.
    day_job = _stream(db, "Day Job")
    refused = client.post("/api/v2/vault/payments", json={"stream_id": day_job.id, "amount_cents": 500000})
    assert refused.status_code == 422 and "salary" in refused.json()["detail"]
    assert client.post("/api/v2/vault/payments", json={"stream_id": 999, "amount_cents": 5}).status_code == 404

    # A mistake can be changed, then taken back.
    first = db.exec(select(ReceivedIncome).where(ReceivedIncome.client_id == "p-1")).one()
    client.patch(f"/api/v2/vault/payments/{first.id}", json={"amount_cents": 50000})
    assert db.get(ReceivedIncome, first.id).amount_cents == 50000
    client.delete(f"/api/v2/vault/payments/{first.id}")
    assert db.get(ReceivedIncome, first.id) is None
    assert client.delete(f"/api/v2/vault/payments/{first.id}").status_code == 200  # a resend is harmless


def test_invoices_show_their_state_and_marking_one_paid_logs_the_payment(client, db):
    today = crew_life.local_today(db)
    freelance = _stream(db, "Freelance")
    screen = client.post("/api/v2/vault/invoices", json={"stream_id": freelance.id, "title": "Trailer edit", "amount_cents": 80000,
                                                          "due_on": (today + timedelta(days=3)).isoformat(), "project_id": 3}).json()
    invoice = screen["invoices"][0]
    assert (invoice["state"], invoice["project"], invoice["issued_on"]) == ("due_soon", "Bravado Score", today.isoformat())
    assert screen["summary"]["owed_cents"] == 80000
    draft = client.post("/api/v2/vault/invoices", json={"stream_id": freelance.id, "title": "Logo", "amount_cents": 30000,
                                                        "status": "draft", "client_id": "i-1"}).json()["invoices"]
    logo = next(row for row in draft if row["title"] == "Logo")
    assert logo["state"] == "draft" and logo["issued_on"] is None
    sent = client.patch(f"/api/v2/vault/invoices/{logo['id']}", json={"status": "sent"}).json()
    assert next(row for row in sent["invoices"] if row["id"] == logo["id"])["state"] == "sent"
    assert client.patch(f"/api/v2/vault/invoices/{logo['id']}", json={"status": "paid"}).status_code == 422

    paid = client.post(f"/api/v2/vault/invoices/{invoice['id']}/paid", json={}).json()
    assert [row["title"] for row in paid["paid_invoices"]] == ["Trailer edit"]
    assert paid["paid_invoices"][0]["paid_on"] == today.isoformat()
    payment = paid["payments"][0]
    assert (payment["amount_cents"], payment["stream"], payment["from_invoice"]) == (80000, "Freelance", True)
    client.post(f"/api/v2/vault/invoices/{invoice['id']}/paid", json={})  # twice is harmless
    assert len(db.exec(select(ReceivedIncome)).all()) == 1
    assert client.delete(f"/api/v2/vault/payments/{payment['id']}").status_code == 422
    # Paid by mistake: back to sent, and the payment comes off.
    undone = client.post(f"/api/v2/vault/invoices/{invoice['id']}/unpaid").json()
    assert undone["payments"] == [] and db.get(Invoice, invoice["id"]).status == "sent"


def test_an_overdue_invoice_offers_a_chase_on_the_bridge_at_most_weekly(client, db):
    today = crew_life.local_today(db)
    studio = _stream(db, "Flammington Studios")
    vault.add_invoice(db, studio.id, "Sound design", 120000, due_on=today - timedelta(days=10))
    invoice = db.exec(select(Invoice)).one()
    assert vault.invoice_state(invoice, today) == "overdue"
    assert client.get("/api/v2/vault").json()["summary"]["overdue_cents"] == 120000
    chase = [row for row in bridge_plan.candidates(db, today) if row["kind"] == "chase"]
    assert len(chase) == 1 and chase[0]["invoice_id"] == invoice.id and chase[0]["room"] == "vault"
    assert chase[0]["title"] == "Chase: Sound design" and "10 days overdue" in chase[0]["detail"]
    answered = client.post("/api/v2/suggestions/answer", json={"key": chase[0]["key"], "kind": "chase", "response": "done",
                                                               "invoice_id": invoice.id})
    assert answered.status_code == 200
    assert db.get(Invoice, invoice.id).chased_on == today
    assert not [row for row in bridge_plan.candidates(db, today) if row["kind"] == "chase"]
    assert [row for row in vault.chase_candidates(db, today + timedelta(days=7))]
    glance = vault.glance(db, today)
    assert glance["badge"] == 1 and glance["detail"] == "1 invoice overdue"


def test_the_tax_percentage_is_checked_and_can_be_cleared(client, db):
    assert client.put("/api/v2/vault/tax", json={"percent": 90}).status_code == 422
    assert client.put("/api/v2/vault/tax", json={"percent": 25}).json()["tax"]["percent"] == 25
    screen = client.put("/api/v2/vault/tax", json={"percent": None}).json()
    assert screen["tax"]["percent"] is None and screen["tax"]["set_aside_cents"] is None
    assert vault.financial_year_start(crew_life.local_today(db)).month == 7
