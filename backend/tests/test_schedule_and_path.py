"""Marcus's real schedule and pipeline: day job, shows, booked sessions, main focus, closing dates and the path to leaving."""
import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app import ai, applications, chat_model, crew_life, execution, path, planning, schedule
from app.api import common
from app.main import app
from app.models import (CalendarEvent, CalendarRole, CalendarSyncStatus, CrewMember, EventRule, FinancialProfile, Invoice, Opportunity, PastIncome, Project, ProjectTask,
                        ReceivedIncome, ScheduleSettings)

ZONE = ZoneInfo("Australia/Melbourne")
MONDAY = datetime(2026, 11, 2, 8, 0, tzinfo=ZONE)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(CrewMember(name="Eleanor", role="Execution"))
        session.add(CrewMember(name="Maya", role="Wellbeing, career and money"))
        session.add(CalendarSyncStatus(synced_at=datetime.now(timezone.utc)))
        session.commit()
        yield session


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, common.session_dep, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, common.require_auth, lambda: None)
    return TestClient(app)


def at(day_offset, hour, minute=0):
    return (MONDAY + timedelta(days=day_offset)).replace(hour=hour, minute=minute).astimezone(timezone.utc)


def event(db, title, calendar, day, start, end, **fields):
    db.add(CalendarEvent(external_key=f"{title}-{day}-{start}", uid=f"{title}-{day}-{start}", title=title, calendar_name=calendar, start_at=at(day, start), end_at=at(day, end), **fields))
    db.commit()


def project(db, title, **fields):
    row = Project(title=title, status=fields.pop("status", "active"), priority=fields.pop("priority", "high"), **fields)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def task(db, owner, title, **fields):
    row = ProjectTask(project_id=owner.id, title=title, **fields)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def local_blocks(plan):
    return [datetime.fromisoformat(block["start_at"]).replace(tzinfo=timezone.utc).astimezone(ZONE) for block in plan["blocks"]]


def test_shows_are_never_planned_as_work_and_their_times_are_kept_clear(db):
    show = project(db, "Georgy Girl: The Seekers Musical")
    task(db, show, "Opening Night", due_date=date(2026, 11, 2), start_time="19:00", estimate_minutes=240)
    task(db, show, "Show 2")
    album = project(db, "Album")
    task(db, album, "Mix track 1", estimate_minutes=120, due_date=date(2026, 11, 2))
    db.add(ScheduleSettings(weekday_start="18:00", weekday_end="23:00"))
    db.commit()

    plan = planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))

    assert not [block for block in plan["blocks"] if "Show" in block["title"] or "Night" in block["title"]]
    assert not [unplaced for unplaced in plan["unplaced"] if unplaced["title"] in {"Opening Night", "Show 2"}]
    # A two-hour block can't fit before the show, and the show runs until 11pm.
    assert [unplaced["title"] for unplaced in plan["unplaced"]] == ["Mix track 1"]


def test_morning_of_a_show_day_is_still_free(db):
    show = project(db, "Georgy Girl")
    task(db, show, "Opening Night", due_date=date(2026, 11, 3), start_time="18:00", estimate_minutes=300)
    album = project(db, "Album")
    task(db, album, "Mix track 1", estimate_minutes=120, due_date=date(2026, 11, 3))
    event(db, "Work (BRX)", "BRX", 0, 9, 17)

    plan = planning.plan_week(db, now=(MONDAY + timedelta(days=1)).astimezone(timezone.utc))

    assert local_blocks(plan)[0].hour < 12


def test_evenings_are_used_after_the_day_job_and_weekday_hours_are_not_the_day_job(db):
    album = project(db, "Album")
    task(db, album, "Mix track 1", estimate_minutes=120)
    for day in range(7):
        event(db, "Work (BRX)", "BRX", day, 9, 18)

    plan = planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))

    assert local_blocks(plan)[0].hour >= 18


def test_booked_sessions_count_as_time_on_the_project(db):
    bravado = project(db, "Bravado Score")
    score = task(db, bravado, "Score V1", estimate_minutes=60)
    jetlance = project(db, "JetLance: Launch to Steam", priority="medium")
    model = task(db, jetlance, "Brigandine model (mesh, textures, rig)", estimate_minutes=120)
    event(db, "Bravado Score", "Flammington Studios", 1, 9, 12)
    event(db, "JetLance - Brigandine Model", "Galic Games", 1, 13, 16)

    plan = planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))

    planned = {block["task_id"] for block in plan["blocks"]}
    assert score.id not in planned and model.id not in planned
    booked = {row["project"]: row for row in plan["already_booked"]}
    assert booked["Bravado Score"]["hours"] == 3 and booked["Bravado Score"]["covers"] == ["Score V1"]
    assert booked["JetLance: Launch to Steam"]["covers"] == [model.title]


def test_later_steps_wait_when_sessions_are_already_booked(db):
    bravado = project(db, "Bravado Score")
    for title in ("Score V1", "Final Mix", "Stems"):
        task(db, bravado, title, estimate_minutes=60)
    event(db, "Bravado Score", "Flammington Studios", 1, 9, 12)

    plan = planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))

    assert plan["blocks"] == [] and plan["held_back"] == 2


def test_long_undated_task_lists_wait_their_turn(db):
    game = project(db, "JetLance")
    for index in range(10):
        task(db, game, f"Task {index}", estimate_minutes=60)

    plan = planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))

    assert len(plan["blocks"]) == 2 and plan["held_back"] == 8 and plan["unplaced"] == []


def test_main_focus_limits_other_work_but_leaves_spare_time(db):
    project(db, "Film shoot", priority="main", focus_until=date(2026, 11, 20))
    album = project(db, "Album")
    for index in range(4):
        task(db, album, f"Mix {index}", estimate_minutes=120, due_date=date(2026, 11, 7))

    plan = planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))

    per_day = {}
    for start in local_blocks(plan):
        per_day[start.date()] = per_day.get(start.date(), 0) + 120
    assert plan["blocks"] and max(per_day.values()) <= 120
    assert plan["focus"][0]["project"] == "Film shoot"


def test_all_in_focus_like_a_holiday_suggests_nothing_and_ends_by_itself(db):
    holiday = project(db, "Holiday", priority="main", focus_from=date(2026, 11, 2), focus_until=date(2026, 11, 10), focus_all_in=True)
    album = project(db, "Album")
    task(db, album, "Mix", estimate_minutes=60)

    assert planning.plan_week(db, now=MONDAY.astimezone(timezone.utc))["blocks"] == []
    ended = schedule.housekeeping(db, date(2026, 11, 11))
    db.refresh(holiday)
    assert [row.id for row in ended] == [holiday.id] and holiday.priority == "high"


def test_what_matters_skips_ordinary_events_and_keeps_what_was_marked(db):
    now = datetime.now(timezone.utc)
    soon = now + timedelta(hours=2)
    for title, calendar in (("Family Dinner", "Personal"), ("Work (BRX)", "BRX"), ("Bin: Greens + Rubbish", "Home"), ("Pitch to Screen Australia", "Personal")):
        db.add(CalendarEvent(external_key=title, uid=title, title=title, calendar_name=calendar, start_at=soon, end_at=soon + timedelta(hours=1)))
    db.add(EventRule(title_key="pitch to screen australia", title="Pitch to Screen Australia", important=True))
    today = crew_life.local_today(db)
    db.add(Opportunity(title="Grant", deadline=today + timedelta(days=3), pipeline_stage="interested"))
    db.add(Opportunity(title="Sent grant", deadline=today + timedelta(days=3), pipeline_stage="applied"))
    db.commit()
    owner = project(db, "Album")
    task(db, owner, "Mix track 1")

    titles = [item["title"] for item in execution.next_steps(db, now)["items"]]

    assert titles[0] == "Prepare for Pitch to Screen Australia"
    assert "Grant" in titles and "Mix track 1" in titles and "Sent grant" not in titles
    assert not [title for title in titles if "Family" in title or "BRX" in title or "Bin" in title]


def test_undated_fixed_dates_are_asked_for_and_passed_ones_tick_off(db):
    show = project(db, "Georgy Girl")
    task(db, show, "Show 2")
    past = task(db, show, "Show 3", due_date=date(2026, 11, 1))
    finish = execution.next_steps(db)["finish_lines"][0]
    assert finish["missing"][0].startswith("Add dates to 1 fixed date")
    schedule.housekeeping(db, date(2026, 11, 2))
    db.refresh(past)
    assert past.status == "done"


def test_dates_typed_into_a_show_become_its_date(db):
    show = project(db, "Georgy Girl")
    written = datetime(2026, 10, 28, tzinfo=timezone.utc)
    opening = task(db, show, "Opening Night", description="6th Nov", created_at=written)
    closing = task(db, show, "Closing Night", description="21st Nov", created_at=written)
    next_year = task(db, show, "Show 2", description="Feb 3", created_at=written)
    vague = task(db, show, "Show 3", description="sometime soon")
    work = task(db, show, "Learn lines", description="6th Nov")
    schedule.adopt_written_dates(db)
    for row in (opening, closing, next_year, vague, work):
        db.refresh(row)
    assert (opening.due_date, closing.due_date, next_year.due_date) == (date(2026, 11, 6), date(2026, 11, 21), date(2027, 2, 3))
    assert vague.due_date is None and work.due_date is None
    assert schedule.written_date("31st Feb", date(2026, 1, 1)) is None and schedule.written_date("6th Nov 2028", date(2026, 1, 1)) == date(2028, 11, 6)


def test_calendar_roles_are_guessed_and_can_be_overruled(db, client):
    project(db, "Bravado Score")
    event(db, "Work (BRX)", "BRX", 0, 9, 17)
    event(db, "Bravado Score", "Studio", 0, 18, 20)
    event(db, "Family Dinner", "Personal", 1, 18, 20)
    roles = {row["calendar_name"]: row["role"] for row in client.get("/api/schedule/calendars").json()}
    assert roles == {"BRX": "day_job", "Studio": "project", "Personal": "personal"}
    response = client.put("/api/schedule/calendars/Personal", json={"role": "reminder"})
    assert {row["calendar_name"]: row["role"] for row in response.json()}["Personal"] == "reminder"
    assert db.get(CalendarRole, "Personal").role == "reminder"


def test_reminder_calendars_do_not_block_time(db):
    db.add(CalendarRole(calendar_name="Home", role="reminder"))
    db.commit()
    event(db, "Bins", "Home", 0, 9, 21)
    available = schedule.Availability(db, MONDAY.astimezone(timezone.utc), date(2026, 11, 3))
    assert available.free_windows(date(2026, 11, 2))


def test_passed_deadlines_close_but_applied_work_keeps_waiting(db, client):
    today = crew_life.local_today(db)
    past = today - timedelta(days=2)
    db.add_all([Opportunity(title="Missed", deadline=past, pipeline_stage="interested"), Opportunity(title="Sent", deadline=past, pipeline_stage="applied"),
                Opportunity(title="Live", deadline=today, pipeline_stage="new")])
    db.commit()
    rows = {row["title"]: row for row in client.get("/api/opportunities").json()}
    assert rows["Missed"]["pipeline_stage"] == "closed" and rows["Missed"]["closed_reason"] == "deadline_passed"
    assert rows["Sent"]["pipeline_stage"] == "applied" and rows["Live"]["pipeline_stage"] == "new"
    # Undo sticks, even though the date has still passed.
    assert client.post(f"/api/opportunities/{rows['Missed']['id']}/reopen").json()["pipeline_stage"] == "interested"
    rows = {row["title"]: row for row in client.get("/api/opportunities").json()}
    assert rows["Missed"]["pipeline_stage"] == "interested"


def test_not_this_time_comes_back_on_its_date(db, client):
    today = crew_life.local_today(db)
    item = Opportunity(title="Grant", pipeline_stage="new")
    db.add(item)
    db.commit()
    response = client.post(f"/api/opportunities/{item.id}/not-this-time", json={"reason": "Too busy", "revisit_on": (today + timedelta(days=30)).isoformat()})
    assert response.json()["closed_reason"] == "not_available"
    assert applications.bring_back_due(db, today) == []
    assert [row.id for row in applications.bring_back_due(db, today + timedelta(days=30))] == [item.id]
    db.refresh(item)
    assert item.pipeline_stage == "new" and item.closed_reason == ""


def test_outcomes_are_recorded_counted_and_reach_future_scoring(db, client):
    from app.opportunity_intelligence import _feedback_examples
    rows = [Opportunity(title=f"Application {n}", pipeline_stage="applied") for n in range(2)] + [Opportunity(title="Couldn't make", pipeline_stage="closed", closed_reason="not_available")]
    db.add_all(rows)
    db.commit()
    assert client.post(f"/api/opportunities/{rows[0].id}/outcome", json={"outcome": "won", "value": 5000}).json()["outcome_value_cents"] == 500000
    client.post(f"/api/opportunities/{rows[1].id}/outcome", json={"outcome": "rejected"})
    results = client.get("/api/opportunities/results").json()
    assert results["won"] == 1 and results["rejected"] == 1 and results["win_rate"] == 50
    examples = _feedback_examples(db)
    assert "WON: Application 0" in examples and "Couldn't make" not in examples
    assert client.post(f"/api/opportunities/{rows[0].id}/outcome", json={"outcome": "maybe"}).status_code == 422


def test_duplicates_merge_without_losing_anything(db, client):
    keep = Opportunity(title="Music Jam", pipeline_stage="new", deadline=date(2030, 1, 9))
    other = Opportunity(title="Music Jam", pipeline_stage="interested", deadline=date(2030, 1, 8), pitch_draft="My pitch")
    db.add_all([keep, other])
    db.commit()
    merged = client.post(f"/api/opportunities/{keep.id}/merge", json={"other_id": other.id}).json()
    assert merged["pipeline_stage"] == "interested" and merged["pitch_draft"] == "My pitch" and "2030-01-08" in merged["notes"]
    assert db.get(Opportunity, other.id) is None


def test_time_check_compares_hours_needed_with_free_hours(db):
    today = MONDAY.date()
    db.add_all([Opportunity(title="Quick", deadline=today + timedelta(days=4), estimated_effort_hours=2, pipeline_stage="new"),
                Opportunity(title="Huge", deadline=today + timedelta(days=1), estimated_effort_hours=40, pipeline_stage="new"),
                Opportunity(title="No date", estimated_effort_hours=40, pipeline_stage="new")])
    db.commit()
    checks = applications.time_checks(db, MONDAY.astimezone(timezone.utc), today)
    verdicts = {db.get(Opportunity, key).title: value["verdict"] for key, value in checks.items()}
    assert verdicts == {"Quick": "fits", "Huge": "no", "No date": "open"}


def test_application_pack_is_saved_and_never_trusts_a_bad_reply(db, client, monkeypatch):
    item = Opportunity(title="Grant", description="Asks for a bio and budget.", pipeline_stage="interested")
    db.add(item)
    db.commit()
    seen = []

    async def reply(session, member, messages, tool_schemas=None, force_tool=None, max_output=None):
        seen.append(messages)
        return ai.Completion(json.dumps({"summary": "A grant.", "how_to_apply": "Online form", "check_first": ["You must live in Victoria"],
                                              "items": [{"title": "Short bio", "type": "question", "status": "ready", "answer": "Marcus composes."},
                                                        {"title": "Budget", "type": "document", "status": "ready", "answer": ""}]}), [], "local", "test")
    monkeypatch.setattr(chat_model, "complete", reply)
    from app.models import Credit
    db.add(Credit(title="Bravado", role="Composer", year=2026))
    db.add(Credit(title="Secret job", use_in_pitches=False))
    db.commit()

    response = client.post(f"/api/opportunities/{item.id}/pack").json()
    pack = json.loads(response["application_pack"])
    assert response["pipeline_stage"] == "drafting"
    assert pack["items"][0]["status"] == "ready"
    assert pack["items"][1]["status"] == "needs_you"  # Nothing written, so it can't be ready.
    assert "Bravado" in seen[0][1]["content"] and "Secret job" not in seen[0][1]["content"]

    async def junk(*args, **kwargs):
        return ai.Completion('{"items": []}', [], "local", "test")
    monkeypatch.setattr(chat_model, "complete", junk)
    assert client.post(f"/api/opportunities/{item.id}/pack").status_code == 422


def test_credits_crud_and_import_review(db, client, monkeypatch):
    created = client.post("/api/credits", json={"title": "Bravado", "role": "Composer", "year": 2026, "paid": 1500}).json()
    assert created["paid_cents"] == 150000
    assert client.patch(f"/api/credits/{created['id']}", json={"title": "Bravado Score", "paid": None}).json()["paid_cents"] is None
    assert [row["title"] for row in client.get("/api/credits").json()] == ["Bravado Score"]
    assert client.delete(f"/api/credits/{created['id']}").status_code == 204

    async def reply(*args, **kwargs):
        return ai.Completion(json.dumps({"credits": [{"title": "Georgy Girl", "role": "Lead", "kind": "theatre", "year": 2026}, {"title": ""}, {"title": "Old", "year": 12}]}), [], "local", "test")
    monkeypatch.setattr(chat_model, "complete", reply)
    found = client.post("/api/credits/import", json={"text": "Georgy Girl, lead, 2026"}).json()
    assert [row["title"] for row in found] == ["Georgy Girl", "Old"] and found[1]["year"] is None
    assert client.get("/api/credits").json() == []  # Reviewing comes first.


def test_path_uses_records_and_never_invents_a_date(db):
    today = date(2026, 11, 15)
    db.add(FinancialProfile(replacement_income_target=6000, current_monthly_income=6000, desired_employment_fraction=.6, creative_monthly_income=267))
    db.commit()
    data = path.summary(db, today)
    assert data["basis"] == "estimate" and data["current_cents"] == 26700 and data["progress_percent"] == 4
    assert data["pace"]["status"] == "no_date" and data["first_step"]["cents"] == 240000
    assert data["forecast"]["reaches_target_month"] is None
    assert any("leave by" in gap for gap in data["gaps"])

    owner = project(db, "Commissions")
    db.add(ReceivedIncome(project_id=owner.id, amount_cents=300000, received_on=date(2026, 10, 5)))
    db.add(PastIncome(month="2026-09", amount_cents=300000))
    db.add(PastIncome(month="2026-08", amount_cents=300000))
    db.commit()
    data = path.summary(db, today)
    assert data["basis"] == "records" and data["current_cents"] == 300000


def test_steady_income_does_reach_the_target(db):
    today = date(2026, 11, 15)
    db.add(FinancialProfile(replacement_income_target=1000))
    project(db, "Game", expected_income_cents=100000, expected_income_on=date(2027, 3, 1), income_repeats_monthly=True)
    assert path.summary(db, today)["forecast"]["reaches_target_month"] == "2027-05"


def test_forecast_and_ranking_use_stated_values(db):
    today = date(2026, 11, 15)
    db.add(FinancialProfile(replacement_income_target=1000))
    owner = project(db, "Bravado", expected_income_cents=500000, expected_income_on=date(2027, 1, 10))
    task(db, owner, "Score V1", estimate_minutes=600)
    db.add(Invoice(project_id=owner.id, title="Deposit", amount_cents=100000, status="sent", due_on=date(2026, 12, 1)))
    db.add(Opportunity(title="Big grant", pipeline_stage="applied", expected_value_cents=1000000, deadline=date(2026, 12, 1)))
    db.add(Opportunity(title="Grant ceiling", pipeline_stage="new", compensation="Up to $300,000", deadline=date(2026, 12, 1)))
    db.add(Opportunity(title="Mystery", pipeline_stage="new"))
    db.commit()
    data = path.summary(db, today)
    months = {row["month"]: row for row in data["forecast"]["months"]}
    assert months["2026-12"]["secured_cents"] == 100000 and months["2027-01"]["planned_cents"] == 500000
    assert months["2027-01"]["possible_cents"] == 300000  # 30% of $10,000, about 60 days after closing.
    assert data["forecast"]["unconfirmed_values"] == 1
    # One big month isn't reaching the target: income has to stay there.
    assert data["forecast"]["reaches_target_month"] is None
    ranked = [row["title"] for row in data["movers"]]
    assert ranked.index("Bravado") < ranked.index("Mystery")
    assert next(row for row in data["movers"] if row["title"] == "Mystery")["needs_value"] is True


def test_value_from_text_reads_only_what_is_stated():
    assert applications.value_from_text("Up to $10,000") == 1000000
    assert applications.value_from_text("$5k-$20k") == 500000
    assert applications.value_from_text("Competitive salary") is None


def test_pace_is_measured_from_the_day_a_date_is_chosen(db, client):
    db.add(FinancialProfile(replacement_income_target=6000, creative_monthly_income=267))
    db.commit()
    today = crew_life.local_today(db)
    data = client.patch("/api/path", json={"leave_by": (today + timedelta(days=365)).isoformat()}).json()
    assert data["pace"]["status"] == "on_pace" and data["pace"]["monthly_step_cents"] > 0
    assert client.patch("/api/path", json={"leave_by": "2020-01-01"}).status_code == 422


def test_crew_sees_shows_as_booked_and_day_job_as_busy_time(db):
    from app import calendar_service, tools
    show = project(db, "Georgy Girl", priority="main", focus_until=date(2030, 1, 1))
    task(db, show, "Opening Night", due_date=date(2030, 1, 1), start_time="19:00")
    task(db, show, "Learn the harmonies")
    now = datetime.now(timezone.utc)
    db.add(CalendarEvent(external_key="brx", uid="brx", title="Work (BRX)", calendar_name="BRX", start_at=now + timedelta(days=1), end_at=now + timedelta(days=1, hours=8)))
    db.commit()
    context = tools.project_context([show], db)
    assert "MAIN FOCUS" in context and "they need no prep" in context
    assert "Tracked tasks: Learn the harmonies" in context and "Opening Night (2030-01-01 19:00)" in context
    agenda = calendar_service.context(db)
    assert "Day job:" in agenda and "Main focus right now: Georgy Girl" in agenda
