"""Catch-up slice C: app-wide Settings (AI spending read only, notification budget, export everything)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import CalendarEvent, ClaudeUsage, NotificationSettings, PushSubscription, Room
from datetime import datetime, timezone


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(vapid_private_key="PRIVATE-KEY", vapid_public_key="PUBLIC", widget_token_hash="WIDGET-HASH"))
        session.commit()
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setenv("APP_PASSWORD", "open-sesame")
    monkeypatch.setenv("ANTHROPIC_MONTHLY_SPEND_LIMIT_USD", "10")
    monkeypatch.setenv("ANTHROPIC_DAILY_CALL_LIMIT", "60")
    devices._pair_failures.clear()
    client = TestClient(app)
    token = client.post("/api/v2/devices/pair", json={"password": "open-sesame", "name": "Test"}).json()["token"]
    client.headers["Authorization"] = f"Bearer {token}"
    client.token = token
    return client


def test_ai_spending_is_shown_with_a_warning_from_80_percent(client, db):
    db.add(ClaudeUsage(status="complete", cost_usd=8.5))
    db.add(ClaudeUsage(status="failed", cost_usd=5.0))  # not billed
    db.commit()
    ai = client.get("/api/v2/settings").json()["ai"]
    assert ai["month_spend_cents"] == 850 and ai["month_spend_limit_cents"] == 1000
    assert ai["today_calls"] == 1 and ai["share"] == 0.85
    assert ai["warning"].startswith("85%") and ai["resets_at"]


def test_no_warning_under_80_percent_and_caps_cannot_be_changed(client, db):
    db.add(ClaudeUsage(status="complete", cost_usd=1.0))
    db.commit()
    body = client.get("/api/v2/settings").json()
    assert body["ai"]["warning"] is None and body["ship"]["answered_at"]
    assert client.put("/api/v2/settings/ai", json={"month_spend_limit_cents": 99999}).status_code in (404, 405)


def test_notification_budget_and_quiet_hours(client, db):
    assert client.get("/api/v2/settings").json()["notifications"] == {"enabled": True, "max_per_day": 8, "quiet_hours": "22:00-08:00"}
    saved = client.put("/api/v2/settings/notifications", json={"max_per_day": 3, "quiet_hours": "21:30 - 07:00"}).json()
    assert saved == {"enabled": True, "max_per_day": 3, "quiet_hours": "21:30-07:00"}
    assert client.put("/api/v2/settings/notifications", json={"quiet_hours": "late"}).status_code == 422
    assert client.put("/api/v2/settings/notifications", json={"max_per_day": 50}).status_code == 422
    assert client.put("/api/v2/settings/notifications", json={"enabled": False}).json()["enabled"] is False


def test_export_has_every_table_and_no_secrets(client, db):
    db.add(Room(key="bridge", name="Bridge"))
    db.add(PushSubscription(endpoint="https://push.example/SECRET-ENDPOINT", subscription_json="{}"))
    db.add(CalendarEvent(external_key="gig-1", uid="gig-1", title="Gig", start_at=datetime(2026, 12, 9, tzinfo=timezone.utc), end_at=datetime(2026, 12, 9, 1, tzinfo=timezone.utc),
                         calendar_url="webcal://p01.example/published/SECRET-CAL"))
    db.commit()
    response = client.get("/api/v2/export")
    assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
    text = response.text
    for secret in ("PRIVATE-KEY", "WIDGET-HASH", "SECRET-ENDPOINT", "SECRET-CAL", client.token):
        assert secret not in text
    body = response.json()
    assert body["starship_export"] == 1
    assert body["tables"]["room"][0]["name"] == "Bridge" and body["tables"]["calendarevent"][0]["title"] == "Gig"
    assert "pushsubscription" not in body["tables"]
    assert "token_hash" in body["left_out"]["columns"]["device"] and "token_hash" not in body["tables"]["device"][0]
    assert body["counts"]["room"] == 1
