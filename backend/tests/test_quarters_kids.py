"""Phase 5 slice E: the kids in the Quarters (profiles, routines, milestones, school, their admin, activity ideas)."""
from datetime import timedelta

from sqlmodel import select

from app import day_context, quarters
from app.models import CalendarEvent, DayOverride, Milestone, Person, Routine
from tests.test_gym import TODAY, at
from tests.test_quarters import _setup
from tests.test_quarters_partner import _weather
from tests.test_wardrobe import client, db  # noqa: F401

SATURDAY, SUNDAY = TODAY + timedelta(days=5), TODAY + timedelta(days=6)


def _kid(client, **extra):
    return client.put("/api/v2/quarters/people", json={"client_id": "kid-1", "name": "Flynn", "circle": "child",
                                                       "birthday": {"month": 3, "day": 2, "year": 2023}, **extra}).json()


def test_a_child_has_a_profile_of_their_own(db, client, monkeypatch):
    _setup(db, monkeypatch)
    kid = _kid(client, school="Little Gum Kinder, Possums room", school_info="Drop-off 8:30. Hat every day.")
    assert kid["school"] == "Little Gum Kinder, Possums room"
    again = client.put("/api/v2/quarters/people", json={"id": kid["id"], "name": "Flynn", "circle": "child",
                                                                "birthday": {"month": 3, "day": 2, "year": 2023}}).json()
    assert again["school_info"] == "Drop-off 8:30. Hat every day."  # left alone when not sent
    screen = client.get("/api/v2/quarters").json()
    [row] = screen["kids"]["children"]
    assert row["name"] == "Flynn" and row["age"] == "3 years old" and screen["people"]["people"] == []
    assert any(item["title"] == "Flynn's birthday" for item in screen["people"]["dates"])  # still in Coming up
    client.put("/api/v2/quarters/people", json={"client_id": "kid-2", "name": "Baby", "circle": "child",
                                                "birthday": {"month": 2, "day": 7, "year": 2026}})
    assert [k["age"] for k in client.get("/api/v2/quarters").json()["kids"]["children"]] == ["10 months old", "3 years old"]


def test_a_routine_from_their_card_is_theirs_and_still_a_routine(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _kid(client)
    made = client.post("/api/v2/routines", json={"title": "Flynn's bedtime", "time_segment": "evening", "child": "kid-1",
                                                 "steps": [{"title": "Bath", "minutes": 10}, {"title": "Two books", "minutes": 15}]}).json()
    assert made["room"] == "quarters" and made["minutes"] == 25
    assert client.get("/api/v2/habits").json()["routines"][0]["title"] == "Flynn's bedtime"  # runs from the Bridge as usual
    client.put(f"/api/v2/routines/{made['id']}/days/{TODAY.isoformat()}", json={"done": True})
    [row] = client.get("/api/v2/quarters").json()["kids"]["children"]
    assert row["routines"][0]["title"] == "Flynn's bedtime" and row["routines"][0]["done_today"]
    assert client.post("/api/v2/routines", json={"title": "Stray", "child": "nobody"}).status_code == 422
    client.delete("/api/v2/quarters/people/kid-1")
    assert not db.get(Routine, made["id"]).active  # removing the child stops their routines too


def test_milestones_and_their_admin(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _kid(client)
    first = client.put("/api/v2/quarters/milestones", json={"client_id": "m1", "person": "kid-1", "title": "First steps",
                                                            "on": "2024-03-20"}).json()
    client.put("/api/v2/quarters/milestones", json={"client_id": "m2", "person": "kid-1", "title": "Rode a bike", "on": TODAY.isoformat()})
    client.put("/api/v2/quarters/milestones", json={"client_id": "m1", "person": "kid-1", "title": "First steps"})  # a repeat
    assert len(db.exec(select(Milestone)).all()) == 2
    assert first["when"] == "20 Mar 2024 · 2 years ago"
    client.put("/api/v2/quarters/admin", json={"client_id": "a1", "kind": "appointment", "title": "Dentist", "person": "flynn",
                                              "due": (TODAY + timedelta(days=3)).isoformat()})
    client.put("/api/v2/quarters/admin", json={"client_id": "a2", "kind": "renewal", "title": "Car rego", "person": "Marcus",
                                              "due": (TODAY + timedelta(days=3)).isoformat()})
    [row] = client.get("/api/v2/quarters").json()["kids"]["children"]
    assert [m["title"] for m in row["milestones"]] == ["Rode a bike", "First steps"]
    assert [a["title"] for a in row["admin"]] == ["Dentist"]
    assert client.put("/api/v2/quarters/milestones", json={"title": "Orphan"}).status_code == 422
    assert client.delete("/api/v2/quarters/milestones/m2").json() == {"ok": True}
    assert len(client.get("/api/v2/quarters").json()["kids"]["children"][0]["milestones"]) == 1


def test_activity_ideas_fit_a_day_off_and_the_weather(db, client, monkeypatch):
    _setup(db, monkeypatch)
    for key, text, setting in (("k1", "Playground and a babyccino", "outdoor"), ("k2", "Library story time", "indoor")):
        client.put("/api/v2/quarters/ideas", json={"client_id": key, "for_whom": "kids", "text": text, "setting": setting})
    assert quarters.kids_day(db, at(9)) == SATURDAY  # a Monday at work: the weekend's next
    db.add(DayOverride(date_key=(TODAY + timedelta(days=2)).isoformat(), day_type="day_off"))
    db.commit()
    assert quarters.kids_day(db, at(9)) == TODAY + timedelta(days=2)  # a day off counts
    db.add(CalendarEvent(external_key="e1", uid="e1", title="Swimming", start_at=at(9, TODAY + timedelta(days=2)),
                         end_at=at(17, TODAY + timedelta(days=2))))
    db.commit()
    assert quarters.kids_day(db, at(9)) == SATURDAY  # booked all day
    _weather(db, SATURDAY, high=12, rain=80, label="Rain")
    kids = client.get("/api/v2/quarters").json()["kids"]
    assert kids["day"]["words"] == "Saturday" and kids["day"]["outdoor"] is False
    assert [p["text"] for p in kids["picks"]] == ["Library story time"]
    assert kids["ideas"][0]["for_whom"] == "kids"
    used = client.post("/api/v2/quarters/ideas/k2/used").json()
    assert used["last_used"] == TODAY.isoformat()
    assert client.get("/api/v2/quarters").json()["partner"]["ideas"] == []  # date ideas and kids' ideas stay apart


def test_today_counts_until_three(db, monkeypatch):
    _setup(db, monkeypatch)
    assert quarters.kids_day(db, at(10, SATURDAY)) == SATURDAY
    assert quarters.kids_day(db, at(16, SATURDAY)) == SUNDAY


def test_the_steward_sees_the_kids_in_chat(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _kid(client, school="Little Gum Kinder")
    client.put("/api/v2/quarters/milestones", json={"person": "kid-1", "title": "First swim lesson", "on": TODAY.isoformat()})
    assert "The kids: Flynn (3 years old), Little Gum Kinder, latest milestone: First swim lesson." in quarters.chat_context(db)
