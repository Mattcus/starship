"""The big tally and its drill-downs: by month, by quest (rolled up) and by kind."""
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import crew_life
from app.api import common
from app.main import app
from app.models import CalendarSyncStatus, Invoice, PastIncome, Project, ReceivedIncome

TODAY = date(2026, 11, 24)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(crew_life, "local_today", lambda session: TODAY)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CalendarSyncStatus(synced_at=datetime.now(timezone.utc)))
        main = Project(title="Earn my living", status="active", quest_type="main", target_cents=600000, target_period="monthly")
        session.add(main)
        session.commit()
        bravado = Project(title="Bravado Score", status="active", parent_id=main.id, target_cents=300000, target_period="total")
        quiet = Project(title="Nothing earned", status="active")
        session.add_all([bravado, quiet])
        session.commit()
        session.add_all([
            ReceivedIncome(project_id=bravado.id, amount_cents=75000, received_on=date(2026, 11, 3), receipt_type="deposit"),
            ReceivedIncome(project_id=bravado.id, amount_cents=150000, received_on=date(2026, 9, 20), receipt_type="payment"),
            ReceivedIncome(project_id=main.id, amount_cents=20000, received_on=date(2026, 11, 10), receipt_type="royalty"),
            ReceivedIncome(project_id=bravado.id, amount_cents=99900, received_on=date(2025, 6, 1)),  # outside the 12 months
            PastIncome(month="2026-01", amount_cents=40000),
            Invoice(project_id=bravado.id, title="Final", amount_cents=50000, status="sent", due_on=date(2026, 11, 1)),
        ])
        session.commit()
        monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: session)
        monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
        yield TestClient(app)


def test_tally_adds_up_and_drills_down(client):
    data = client.get("/api/money/tally").json()
    assert data["total_cents"] == 75000 + 150000 + 20000 + 40000
    assert data["this_month_cents"] == 95000
    november = data["months"][-1]
    assert november["month"] == "2026-11" and [row["amount_cents"] for row in november["receipts"]] == [20000, 75000]
    assert next(row for row in data["months"] if row["month"] == "2026-01")["entered_cents"] == 40000

    quests = {row["title"]: row for row in data["by_quest"]}
    assert "Nothing earned" not in quests
    assert quests["Earn my living"]["year_cents"] == 245000  # rolls up Bravado
    assert quests["Earn my living"]["target"] == {"cents": 600000, "monthly": True, "towards_cents": 95000, "percent": 16}
    assert quests["Bravado Score"]["target"]["towards_cents"] == 324900 and quests["Bravado Score"]["target"]["percent"] == 100
    assert quests["Bravado Score"]["inside"] == "Earn my living"

    kinds = [row["kind"] for row in data["by_kind"]]
    assert kinds == ["payment", "deposit", "royalty", "entered"]
    assert data["owed"] == {"cents": 50000, "count": 1, "overdue_cents": 50000}


def test_today_tally_counts_entered_months_too(client):
    months = client.get("/api/money/summary").json()["months"]
    assert next(row for row in months if row["month"] == "2026-01")["received_cents"] == 40000
