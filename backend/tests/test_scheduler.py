import asyncio
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlmodel import SQLModel, Session, create_engine, select
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app import ai, notifications, scheduler
from app.meetings import create_meeting, run_meeting
from app.models import CalendarEvent, CalendarSyncStatus, CrewMember, Nudge, NotificationSettings, Project, ProactiveReview, PushSubscription
from app.scheduler import check_in_slot, in_quiet_hours


def make_session():
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(test_engine)
    return Session(test_engine)


def test_quiet_hours_crossing_midnight_and_timezone():
    settings = NotificationSettings(quiet_hours="22:00-08:00", timezone="Australia/Melbourne")
    assert in_quiet_hours(datetime(2026, 1, 1, 13, 30, tzinfo=timezone.utc), settings)
    assert not in_quiet_hours(datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc), settings)


def test_quiet_hours_same_day_interval():
    settings = NotificationSettings(quiet_hours="13:00-14:00", timezone="UTC")
    assert in_quiet_hours(datetime(2026, 1, 1, 13, 30, tzinfo=timezone.utc), settings)
    assert not in_quiet_hours(datetime(2026, 1, 1, 14, 0, tzinfo=timezone.utc), settings)


def test_scheduled_crew_check_in_windows():
    zone = ZoneInfo("Australia/Melbourne")
    assert check_in_slot(datetime(2026, 4, 1, 8, 0, tzinfo=zone)) == "morning"
    assert check_in_slot(datetime(2026, 4, 1, 11, 59, tzinfo=zone)) == "morning"
    assert check_in_slot(datetime(2026, 4, 1, 12, 0, tzinfo=zone)) is None
    assert check_in_slot(datetime(2026, 4, 1, 18, 59, tzinfo=zone)) is None
    assert check_in_slot(datetime(2026, 4, 1, 19, 0, tzinfo=zone)) == "evening"
    assert check_in_slot(datetime(2026, 4, 1, 21, 59, tzinfo=zone)) == "evening"
    assert check_in_slot(datetime(2026, 4, 1, 22, 0, tzinfo=zone)) is None


def test_recurring_meeting_saves_transcript_summary_and_reminder(monkeypatch):
    with make_session() as session:
        member = CrewMember(name="Mira", role="Planner")
        session.add(member)
        session.commit()
        session.refresh(member)
        meeting = create_meeting(session, "Weekly planning", datetime.now(timezone.utc) - timedelta(minutes=1), "weekly", [member.id])
        calls = 0

        async def fake_complete(_member, _messages, tool_schemas=None):
            nonlocal calls
            calls += 1
            if calls == 1:
                return ai.Completion("The launch plan needs a clear next step.", [], "ollama", "qwen3.5:4b")
            return ai.Completion("Mira recommends choosing the next step.\n- ACTION: Pick a launch milestone.", [], "ollama", "qwen3.5:4b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        result = asyncio.run(run_meeting(session, meeting, scheduled=True))
        assert result.status == "scheduled"
        assert result.scheduled_at > datetime.now(timezone.utc)
        assert json.loads(result.transcript)[0]["speaker"] == "Mira"
        assert "Mira recommends" in result.summary
        assert json.loads(result.action_items) == ["Pick a launch milestone."]
        assert session.exec(select(Nudge)).first() is not None


def test_one_off_meeting_is_marked_complete(monkeypatch):
    with make_session() as session:
        member = CrewMember(name="Mira")
        session.add(member)
        session.commit()
        session.refresh(member)
        meeting = create_meeting(session, "Stand-up", datetime.now(timezone.utc), "none", [member.id])

        async def fake_complete(_member, _messages, tool_schemas=None):
            return ai.Completion("No blockers.", [], "ollama", "qwen3.5:4b")

        monkeypatch.setattr(ai, "complete", fake_complete)
        result = asyncio.run(run_meeting(session, meeting, scheduled=True))
        assert result.status == "completed"


def test_scheduler_generates_deduplicated_reminders_with_daily_limit(monkeypatch):
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(test_engine)
    monkeypatch.setattr(scheduler, "engine", test_engine)
    monkeypatch.setattr(notifications, "engine", test_engine)
    # Exercise active scheduling deterministically, regardless of when pytest runs.
    fixed_now = datetime.now(ZoneInfo("Australia/Melbourne")).replace(
        hour=10, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)
    monkeypatch.setattr(scheduler, "utcnow", lambda: fixed_now)

    async def fake_review(session, member, reason):
        source_key = f"moment-{reason.key}"
        existing = session.exec(select(Nudge).where(Nudge.source_key == source_key)).first()
        if existing:
            return None
        nudge = Nudge(title=f"{member.name}: useful update", message="A current, relevant update.",
                      kind="crew_review", crew_member_id=member.id, source_key=source_key)
        session.add(nudge)
        session.add(ProactiveReview(source_key=source_key, crew_member_id=member.id, result="message"))
        session.flush()
        return nudge

    monkeypatch.setattr(scheduler.crew_moments, "check_in", fake_review)

    async def quiet_round(session, name, local_now, budget):
        return []
    monkeypatch.setattr(scheduler.crew_rhythm, "run_round", quiet_round)
    with Session(test_engine) as session:
        local_today = fixed_now.astimezone(ZoneInfo("Australia/Melbourne")).date()
        session.add(NotificationSettings(timezone="Australia/Melbourne", max_per_day=2))
        session.add(Project(title="Launch", status="active", deadline=local_today + timedelta(days=1)))
        session.add(CrewMember(name="Mira", check_in_frequency="daily"))
        session.commit()

    asyncio.run(scheduler.scheduler_tick())
    asyncio.run(scheduler.scheduler_tick())
    with Session(test_engine) as session:
        reminders = session.exec(select(Nudge)).all()
        assert len(reminders) == 2
        assert {item.kind for item in reminders} == {"deadline", "crew_review"}


def test_push_delivery_accepts_generated_vapid_pem(monkeypatch):
    import pywebpush
    from app.notifications import _send_one

    private = ec.generate_private_key(ec.SECP256R1())
    pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode("ascii")
    captured = {}

    def fake_webpush(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(pywebpush, "webpush", fake_webpush)
    subscription = PushSubscription(endpoint="https://push.example/device",
                                    subscription_json=json.dumps({"endpoint": "https://push.example/device",
                                                                 "keys": {"p256dh": "key", "auth": "secret"}}))
    assert _send_one(subscription, {"title": "Hello"}, pem) == (True, False, None)
    assert captured["vapid_claims"]["sub"].startswith("https://")


def test_chat_push_preview_contains_the_actual_reply_and_is_bounded():
    payload = notifications.chat_notification_payload("Mira replied", "  I checked the live project.\nThe next task is review.  ", "/?section=Crew")
    assert payload["body"] == "I checked the live project. The next task is review."
    assert payload["title"] == "Mira replied"
    assert payload["url"] == "/?section=Crew"
    long_payload = notifications.chat_notification_payload("Crew", "x" * 500, "/")
    assert len(long_payload["body"]) == 240


def test_chat_push_retries_transient_delivery_failure(monkeypatch):
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(test_engine)
    monkeypatch.setattr(notifications, "engine", test_engine)
    active_time = datetime.now(ZoneInfo("Australia/Melbourne")).replace(
        hour=10, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)
    monkeypatch.setattr(notifications, "utcnow", lambda: active_time)
    endpoint = "https://push.example/retry-device"
    notifications._active_devices.pop(endpoint, None)
    with Session(test_engine) as session:
        session.add(NotificationSettings(vapid_private_key="test-key"))
        session.add(PushSubscription(endpoint=endpoint, subscription_json=json.dumps({"endpoint": endpoint,
                            "keys": {"p256dh": "key", "auth": "secret"}})))
        session.commit()
    calls = 0

    def fake_send(_subscription, _payload, _private_key):
        nonlocal calls
        calls += 1
        return (False, False, "Could not reach the push service. Check that the Mac mini has internet access.") if calls == 1 else (True, False, None)

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(notifications, "_send_one", fake_send)
    monkeypatch.setattr(notifications.asyncio, "sleep", no_wait)
    assert asyncio.run(notifications.deliver_chat_reply("Mira replied", "/", body="A useful response")) == 1
    assert calls == 2


def test_automatic_calendar_sync_mirrors_events_and_skips_when_unconfigured(monkeypatch):
    from app import calendar_service
    session = make_session()
    start = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)
    session.add(CalendarEvent(external_key="gone", uid="old", title="Cancelled", start_at=start, end_at=start + timedelta(hours=1)))
    session.commit()
    remote = [{"external_key": "cal/new/1", "uid": "new", "calendar_url": "cal", "calendar_name": "Home", "calendar_color": "",
               "title": "Rehearsal", "description": "", "start_at": start, "end_at": start + timedelta(hours=2), "all_day": False}]
    monkeypatch.setattr(calendar_service, "fetch_events", lambda a, b, read=None: ("Home", remote))
    result = asyncio.run(calendar_service.sync_cached_calendar(session, start - timedelta(days=1), start + timedelta(days=1)))
    titles = [event.title for event in session.exec(select(CalendarEvent)).all()]
    assert result["events"] == 1 and titles == ["Rehearsal"]
    assert session.get(CalendarSyncStatus, 1).event_count == 1

    called = []
    monkeypatch.setattr(calendar_service, "configured", lambda: False)
    monkeypatch.setattr(calendar_service, "sync_cached_calendar", lambda *a, **k: called.append(1))
    asyncio.run(scheduler.calendar_sync_job())
    assert called == []
