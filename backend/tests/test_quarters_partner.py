"""Phase 5 slice D: his wife in the Quarters (date nights, ideas by weather and free evenings, break days)."""
import json
from datetime import date, timedelta

from sqlmodel import select

from app import quarters
from app.models import ActivityIdea, CalendarEvent, Gathering, Person, ProposedBlock, WeatherCache
from tests.test_gym import TODAY, at
from tests.test_quarters import _setup
from tests.test_wardrobe import client, db  # noqa: F401

FRIDAY, SATURDAY = TODAY + timedelta(days=4), TODAY + timedelta(days=5)


def _her(db, **extra):
    return quarters.save_person(db, {"name": "Mia", "circle": "partner", **extra}, now=at(9, TODAY - timedelta(days=30)))


def _weather(db, day: date, high: int, rain: int, label: str = "Fine"):
    db.add(WeatherCache(forecast_date=day.isoformat(), summary=json.dumps({"label": label, "high": high, "low": high - 8, "rain_chance": rain})))
    db.commit()


def test_there_is_one_of_her(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _her(db, datenight_days=14)
    again = client.put("/api/v2/quarters/people", json={"client_id": "new-phone-id", "name": "Mia", "circle": "partner", "break_days": 61}).json()
    assert len(db.exec(select(Person)).all()) == 1
    assert again["datenight_days"] == 14 and again["break_days"] == 61  # a missing rhythm is left alone
    screen = client.get("/api/v2/quarters").json()
    assert screen["partner"]["person"]["name"] == "Mia" and screen["people"]["people"] == []  # not in Family or Friends


def test_a_date_night_falls_due_then_booking_one_makes_a_ghost_block(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _her(db, datenight_days=14)
    [row] = quarters.partner_pressing(db, TODAY)
    assert row["title"] == "Plan a date night" and row["overdue"] is False and row["person"] == "Mia"
    info = quarters.partner_json(db, TODAY, at(9))
    assert info["date_due"] and info["evening"]["date"] == FRIDAY.isoformat() and info["evening"]["words"] == "Friday night"
    booked = client.post("/api/v2/quarters/partner/date-night", json={}).json()
    assert booked["on"] == FRIDAY.isoformat() and booked["at_time"] == "18:30" and booked["status"] == "planned"
    block = db.exec(select(ProposedBlock)).one()
    assert block.status == "proposed" and block.tags == "datenight" and block.title == "Date night"
    assert quarters.partner_pressing(db, TODAY) == []  # one's planned
    client.post("/api/v2/quarters/partner/date-night", json={})  # a repeat books nothing more
    assert len(db.exec(select(ProposedBlock)).all()) == 1 and len(db.exec(select(Gathering)).all()) == 1


def test_we_had_one_logs_it_and_restarts_the_clock(db, monkeypatch):
    _setup(db, monkeypatch)
    _her(db, datenight_days=14)
    assert quarters.done_from_key(db, f"datenight-1-{TODAY.isoformat()}")
    info = quarters.partner_json(db, TODAY, at(9))
    assert info["last_date"] == TODAY.isoformat() and info["date_words"] == "Last one today" and not info["date_due"]
    quarters.log_date_night(db)  # twice in a night is still one
    assert len(db.exec(select(Gathering)).all()) == 1
    assert quarters.partner_pressing(db, TODAY + timedelta(days=13)) == []
    assert quarters.partner_pressing(db, TODAY + timedelta(days=14))[0]["when"] == "Last one 2 weeks ago"


def test_ideas_fit_the_weather_and_take_turns(db, monkeypatch):
    _setup(db, monkeypatch)
    _her(db)
    for text, setting in (("Picnic at the gardens", "outdoor"), ("Cooking class", "indoor"), ("Night market", "either")):
        quarters.save_idea(db, {"text": text, "setting": setting, "for_whom": "date"})
    _weather(db, FRIDAY, high=11, rain=70, label="Showers")
    assert [i.text for i in quarters.pick_ideas(db, "date", FRIDAY)] == ["Cooking class", "Night market"]
    _weather(db, SATURDAY, high=26, rain=5)
    assert quarters.pick_ideas(db, "date", SATURDAY)[0].text == "Picnic at the gardens"
    quarters.book_date_night(db, SATURDAY, str(quarters.pick_ideas(db, "date", SATURDAY)[0].id))
    assert quarters.pick_ideas(db, "date", SATURDAY)[0].text != "Picnic at the gardens"  # used: back of the queue
    assert db.exec(select(Gathering)).one().title == "Date night: Picnic at the gardens"
    info = quarters.partner_json(db, TODAY, at(9))
    assert info["evening"]["weather"] == "Showers, 11°, 70% rain" and info["evening"]["outdoor"] is False


def test_a_busy_evening_is_skipped(db, monkeypatch):
    _setup(db, monkeypatch)
    db.add(CalendarEvent(external_key="e1", uid="e1", title="Gig", start_at=at(19, FRIDAY), end_at=at(23, FRIDAY)))
    db.commit()
    assert quarters.best_evening(db, at(9)) == SATURDAY
    assert quarters.free_evenings(db, at(18))[0] == TODAY + timedelta(days=1)  # tonight is gone after 5 pm


def test_a_break_day_lands_on_a_free_weekend_day_and_a_skip_brings_the_nudge_back(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _her(db, break_days=61)
    assert quarters.partner_pressing(db, TODAY) == []  # set up a month ago: not yet due
    assert quarters.partner_pressing(db, TODAY + timedelta(days=31))[0]["title"] == "Plan a break day for Mia"
    planned = client.post("/api/v2/quarters/partner/break-day", json={}).json()
    assert planned["title"] == "Break day for Mia" and planned["status"] == "proposed"
    block = db.get(ProposedBlock, planned["id"])
    assert block.tags == "breakday" and block.start_at.replace(tzinfo=at(9).tzinfo) == at(9, SATURDAY)
    assert quarters.partner_json(db, TODAY, at(9))["break_words"] == "Planned for Saturday 12 Dec"
    assert quarters.partner_pressing(db, TODAY + timedelta(days=31)) == []
    block.status = "rejected"  # he skipped it in Navigation
    db.add(block)
    db.commit()
    assert quarters.partner_pressing(db, TODAY + timedelta(days=31))[0]["kind"] == "breakday"


def test_the_steward_sees_her_in_chat(db, monkeypatch):
    _setup(db, monkeypatch)
    _her(db, gifts=[{"text": "That blue scarf"}])
    assert "His wife Mia: no date night logged yet; no break day planned yet; things she's mentioned: That blue scarf." in quarters.chat_context(db)


def test_ideas_save_and_hide(db, client, monkeypatch):
    _setup(db, monkeypatch)
    idea = client.put("/api/v2/quarters/ideas", json={"client_id": "i1", "text": "Mini golf", "setting": "outdoor", "cost": 2}).json()
    assert idea["for_whom"] == "date" and idea["cost"] == 2
    assert client.delete("/api/v2/quarters/ideas/i1").json() == {"ok": True}
    assert db.exec(select(ActivityIdea)).one().archived
    assert client.post("/api/v2/quarters/partner/date-night", json={}).status_code == 422  # no wife added yet
