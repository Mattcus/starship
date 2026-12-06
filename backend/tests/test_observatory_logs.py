"""Phase 4 slice B: the captain's log, wins, the week's load, rest planning and wind-down (rules only)."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import captains_log, day_context, observatory, week_load
from app.models import CalendarEvent, Habit, HabitCheck, Nudge, Project, ProjectTask, ProposedBlock, ReceivedIncome
from tests.test_wardrobe import client, db  # noqa: F401

MEL = ZoneInfo("Australia/Melbourne")
MON = date(2026, 12, 7)  # a Monday


def at(hour, minute=0, day=7):
    return datetime(2026, 12, day, hour, minute, tzinfo=MEL).astimezone(timezone.utc)


def mel(monkeypatch):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)


def test_log_entries_and_the_evening_prompt(db, monkeypatch):
    mel(monkeypatch)
    assert captains_log.prompt(db, at(15)) is None  # not before 6pm
    assert captains_log.prompt(db, at(19)) in captains_log.PROMPTS
    captains_log.hide_prompt(db, at(19))
    assert captains_log.prompt(db, at(20)) is None
    assert captains_log.prompt(db, at(19, day=8)) is not None  # back the next evening
    row = captains_log.add_entry(db, "  Good mix session.  ", client_id="l1", now=at(19, day=8))
    assert captains_log.add_entry(db, "Good mix session.", client_id="l1").id == row.id  # a resend
    assert row.text == "Good mix session." and row.day == date(2026, 12, 8)
    assert captains_log.prompt(db, at(20, day=8)) is None  # written today
    captains_log.edit_entry(db, row, archived=True)
    assert captains_log.entries(db) == []
    try:
        captains_log.add_entry(db, "   ")
        assert False
    except ValueError:
        pass


def test_wins_are_collected_and_grouped_by_week(db, monkeypatch):
    mel(monkeypatch)
    quest = Project(title="Bravado Score", status="active")
    db.add(quest)
    db.commit()
    db.add(ProjectTask(project_id=quest.id, title="Final mix", status="done", updated_at=at(10, day=8)))
    db.add(ProjectTask(project_id=quest.id, title="Not yet", status="todo", updated_at=at(10, day=8)))
    db.add(ReceivedIncome(project_id=quest.id, amount_cents=150000, received_on=date(2026, 12, 2)))
    habit = Habit(title="Stretch")
    db.add(habit)
    db.commit()
    for day in (7, 8, 9):
        db.add(HabitCheck(habit_id=habit.id, done_on=date(2026, 12, day)))
    db.commit()
    own = captains_log.add_win(db, "Said no to a bad gig", day=date(2026, 12, 9))
    weeks = captains_log.weeks(db, at(20, day=9))
    assert [w["label"] for w in weeks[:3]] == ["This week", "Last week", "Week of 23 Nov"]
    titles = [w["title"] for w in weeks[0]["wins"]]
    assert "Finished Final mix" in titles and "Kept up Stretch" in titles and "Said no to a bad gig" in titles
    assert "Finished Not yet" not in titles
    assert [w["title"] for w in weeks[1]["wins"]] == ["Paid $1,500"]
    captains_log.remove_win(db, own)
    assert "Said no to a bad gig" not in [w["title"] for w in captains_log.weeks(db, at(20, day=9))[0]["wins"]]


def test_load_levels_and_what_could_give(db, monkeypatch):
    mel(monkeypatch)
    quest = Project(title="Bravado Score", status="active")
    db.add(quest)
    db.commit()
    # Monday: six hours of events, two missions due -> heavy. Booked dates never move.
    db.add(CalendarEvent(uid="e1", external_key="e1", title="Session", calendar_name="Studio", start_at=at(9), end_at=at(15)))
    movable = ProjectTask(project_id=quest.id, title="Send stems", due_date=MON)
    db.add(movable)
    db.add(ProjectTask(project_id=quest.id, title="Show", kind="fixed", due_date=MON))
    db.add(ProposedBlock(title="Content session", start_at=at(16), end_at=at(17)))
    db.commit()
    data = week_load.week(db, at(8))
    monday = data["days"][0]
    assert monday["level"] == "heavy" and data["heavy_days"] >= 1
    moves = [g for g in data["could_give"] if g["kind"] == "move"]
    assert [g["title"] for g in moves] == ["Send stems"]
    assert any(g["kind"] == "skip" for g in data["could_give"])
    target = date.fromisoformat(moves[0]["to"])
    assert target > MON
    week_load.move_mission(db, movable.id, target)
    assert db.get(ProjectTask, movable.id).due_date == target


def test_rest_blocks_quiet_the_crew_once_confirmed(db, monkeypatch):
    mel(monkeypatch)
    monkeypatch.setattr(week_load, "_now", lambda: at(9))
    block = week_load.plan_rest(db, MON, "evening")
    assert block.status == "proposed" and block.tags == "rest"
    assert week_load.plan_rest(db, MON, "day").id == block.id  # one rest block at a time
    assert not observatory.is_calm(db, at(19))  # a ghost doesn't quiet anyone yet
    block.status = "approved"
    db.commit()
    assert observatory.is_calm(db, at(19)) and not observatory.is_calm(db, at(23))
    calm = observatory.calm_json(db, at(19))
    assert calm["kind"] == "rest" and calm["can_end"] is False and calm["label"].startswith("Evening off")
    assert week_load.week(db, at(9))["days"][0]["level"] != "rest"  # an evening off doesn't make it a rest day
    assert week_load.week(db, at(9))["days"][0]["rest"][0]["status"] == "approved"
    tuesday = week_load.plan_rest(db, MON + timedelta(days=1), "day")
    tuesday.status = "approved"
    db.commit()
    assert week_load.week(db, at(9))["days"][1]["level"] == "rest"
    try:
        week_load.plan_rest(db, MON - timedelta(days=1), "evening")
        assert False
    except ValueError:
        pass


def test_winddown_time_routine_and_due_window(db, monkeypatch):
    mel(monkeypatch)
    data = week_load.set_winddown(db, "21:30", create_routine=True)
    assert data["time"] == "21:30" and data["routine"]["title"] == "Wind-down"
    assert week_load.set_winddown(db, None, create_routine=True)["routine"]["id"] == data["routine"]["id"]  # not twice
    assert week_load.winddown_due(db, at(21, 35)) and not week_load.winddown_due(db, at(21, 50))
    assert not week_load.winddown_due(db, at(21, 29))
    try:
        week_load.set_winddown(db, "9.30pm")
        assert False
    except ValueError:
        pass
    assert week_load.set_winddown(db, "")["time"] is None


def test_api_round_trip(client):
    data = client.post("/api/v2/observatory/log", json={"text": "Quiet day.", "client_id": "a"}).json()
    assert data["log"][0]["text"] == "Quiet day."
    entry = data["log"][0]["id"]
    assert client.patch(f"/api/v2/observatory/log/{entry}", json={"archived": True}).json()["log"] == []
    assert client.post("/api/v2/observatory/log", json={"text": " "}).status_code == 422
    data = client.post("/api/v2/observatory/wins", json={"title": "Ran 5k"}).json()
    assert any(w["title"] == "Ran 5k" for w in data["wins"][0]["wins"])
    assert len(data["load"]["days"]) == 7 and data["winddown"]["time"] is None
    assert client.put("/api/v2/observatory/winddown", json={"time": "22:00"}).json()["winddown"]["time"] == "22:00"
    assert client.post("/api/v2/observatory/rest", json={"day": "2020-01-01", "kind": "evening"}).status_code == 422
    assert client.post("/api/v2/observatory/load/move", json={"task_id": 999, "to": "2030-01-01"}).status_code == 404
    assert Nudge  # the wind-down reminder itself is made by the scheduler tick


def test_a_rest_day_can_be_confirmed_over_a_clash(client, db, monkeypatch):
    from app import calendar_service
    monkeypatch.setattr(calendar_service, "create_event", lambda *args, **kwargs: "uid-rest")
    day = date.today() + timedelta(days=2)
    start = datetime.combine(day, datetime.min.time(), MEL).replace(hour=19).astimezone(timezone.utc)
    db.add(CalendarEvent(uid="d1", external_key="d1", title="Family dinner", calendar_name="Home", start_at=start, end_at=start + timedelta(hours=2)))
    db.commit()
    data = client.post("/api/v2/observatory/rest", json={"day": day.isoformat(), "kind": "evening"}).json()
    rest = next(r for d in data["load"]["days"] for r in d["rest"])
    block = db.get(ProposedBlock, rest["id"])
    assert "Family dinner" in block.reason
    assert client.post(f"/api/v2/blocks/{rest['id']}/accept").status_code == 200
    db.refresh(block)
    assert block.status == "approved"
