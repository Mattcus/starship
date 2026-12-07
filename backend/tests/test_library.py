"""Phase 5 slice H: the Library (skills, level checklists from Iris on an approval card, practice, the learning list)."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlmodel import select

from app import ai, chat_model, crew_chat, day_context, library
from app.models import ChatMessage, CrewMember, ProposedBlock, Room, SkillLevel
from tests.test_gym import MEL, TODAY, at
from tests.test_wardrobe import client, db  # noqa: F401


def _setup(db, monkeypatch, hour=19):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    monkeypatch.setattr(library, "_now", lambda: at(hour))

    @contextmanager
    def same():
        yield db
    monkeypatch.setattr(library, "_open_session", same)
    iris = CrewMember(name="Iris", role="Librarian", seat="librarian", backend="ollama", active=True)
    db.add(iris)
    db.commit()
    db.refresh(iris)
    return iris


def _skill(client, **extra):
    return client.put("/api/v2/library/skills", json={"client_id": "piano", "title": "Piano", "area": "Music",
                                                       "minutes_week": 120, **extra}).json()


def _fake_iris(monkeypatch, calls):
    async def complete(session, member, messages, tool_schemas=None, force_tool=None, max_output=None):
        calls.append(messages)
        levels = [{"level": n, "steps": [f"Level {n} step A", f"Level {n} step B"]} for n in range(1, 11)]
        return ai.Completion(text="", tool_calls=[{"name": library.TOOL, "arguments": {"skill_id": 999, "levels": levels,
                                                                                         "why": "Each level builds on the last."}}],
                             provider="claude", model="claude-test")
    monkeypatch.setattr(chat_model, "complete", complete)


def test_seed_opens_the_library_once(db):
    assert library.seed(db) is True
    room = db.get(Room, "library")
    assert (room.state, room.setup_status) == ("on", "done")
    assert library.seed(db) is False


def test_iris_writes_the_levels_on_a_card_and_ticking_levels_up(db, client, monkeypatch):
    iris = _setup(db, monkeypatch)
    calls = []
    _fake_iris(monkeypatch, calls)
    skill = _skill(client)
    assert (skill["level"], skill["checklist"], skill["levels"]) == (0, "none", [])
    asked = client.post(f"/api/v2/library/skills/{skill['id']}/ask-iris").json()
    assert asked["asked"] and asked["librarian"]["name"] == "Iris"
    assert "Piano" in calls[0][0]["content"] and "Music" in calls[0][0]["content"]
    card = db.exec(select(ChatMessage).where(ChatMessage.approval_status == "pending")).one()
    assert card.thread_id == crew_chat.thread_for_member(db, iris).id
    assert card.content.startswith("Library: a checklist for Piano, levels 1 to 10") and "Level 3: Level 3 step A; Level 3 step B" in card.content
    assert db.exec(select(SkillLevel)).all() == []  # nothing until he approves
    screen = client.get("/api/v2/library").json()
    assert screen["skills"][0]["checklist"] == "waiting" and screen["librarian"]["name"] == "Iris"
    assert client.post(f"/api/v2/library/skills/{skill['id']}/ask-iris").json()["asked"] is False  # one card at a time
    crew_chat.resolve_approval(db, card, True)
    piano = client.get("/api/v2/library").json()["skills"][0]
    assert piano["checklist"] == "set" and len(piano["levels"]) == 10 and piano["levels"][0]["steps"][0]["by"] == "Iris"
    assert piano["next"]["level"] == 1
    for step in piano["levels"][0]["steps"]:
        result = client.post(f"/api/v2/library/steps/{step['id']}/tick", json={"done": True}).json()
    assert result["level"] == 1
    client.post(f"/api/v2/library/steps/{step['id']}/tick", json={"done": True})  # safe to repeat
    own = client.put("/api/v2/library/steps", json={"client_id": "s-own", "skill": "piano", "level": 2, "title": "Play Für Elise's opening"}).json()
    assert own["by"] == "" and own["level"] == 2
    for step in client.get("/api/v2/library").json()["skills"][0]["levels"][1]["steps"][:2]:
        client.post(f"/api/v2/library/steps/{step['id']}/tick", json={"done": True})
    assert client.get("/api/v2/library").json()["skills"][0]["level"] == 1  # his own level 2 step isn't ticked yet
    client.post("/api/v2/library/steps/s-own/tick", json={"done": True})
    assert client.get("/api/v2/library").json()["skills"][0]["level"] == 2
    client.post(f"/api/v2/library/steps/{step['id']}/tick", json={"done": False})
    assert client.get("/api/v2/library").json()["skills"][0]["level"] == 1  # unticking drops back
    # Asking again replaces Iris's unticked steps but keeps his own and anything ticked
    client.post(f"/api/v2/library/skills/{skill['id']}/ask-iris")
    crew_chat.resolve_approval(db, db.exec(select(ChatMessage).where(ChatMessage.approval_status == "pending")).one(), True)
    level_two = client.get("/api/v2/library").json()["skills"][0]["levels"][1]["steps"]
    assert [row["title"] for row in level_two].count("Level 2 step A") == 1 and any(row["title"].startswith("Play") for row in level_two)
    assert library.glance(db)["line"] == "Piano: level 1"


def test_a_bad_answer_from_the_model_posts_no_card(db, client, monkeypatch):
    _setup(db, monkeypatch)

    async def complete(session, member, messages, tool_schemas=None, force_tool=None, max_output=None):
        return ai.Completion(text="Sorry", tool_calls=[], provider="ollama", model="qwen")
    monkeypatch.setattr(chat_model, "complete", complete)
    skill = _skill(client)
    client.post(f"/api/v2/library/skills/{skill['id']}/ask-iris")
    assert db.exec(select(ChatMessage).where(ChatMessage.approval_status == "pending")).first() is None
    assert "couldn't get it right" in db.exec(select(ChatMessage)).one().content
    assert client.get("/api/v2/library").json()["skills"][0]["checklist"] == "none"


def test_practice_counts_logs_and_confirmed_blocks(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _skill(client)
    client.put("/api/v2/library/practice", json={"client_id": "p1", "skill": "piano", "minutes": 25, "note": "Scales"})
    client.put("/api/v2/library/practice", json={"client_id": "p1", "skill": "piano", "minutes": 25, "note": "Scales"})  # a repeat
    client.put("/api/v2/library/practice", json={"client_id": "p0", "skill": "piano", "minutes": 40,
                                                  "on": (TODAY - timedelta(days=7)).isoformat()})  # last week
    start = at(9)
    db.add(ProposedBlock(title="Studio: piano part", start_at=start, end_at=start + timedelta(minutes=45), status="approved", tags="skill-1"))
    db.add(ProposedBlock(title="Not yet", start_at=at(20), end_at=at(21), status="approved", tags="skill-1"))
    db.add(ProposedBlock(title="Not his skill", start_at=start, end_at=start + timedelta(minutes=30), status="approved", tags="skill-11"))
    db.commit()
    worked = client.get("/api/v2/library").json()["skills"][0]["practice"]
    assert (worked["week"], worked["total"]) == (70, 110)
    assert [entry["from"] for entry in worked["recent"]] == ["log", "block", "log"]
    client.delete("/api/v2/library/practice/p1")
    assert client.get("/api/v2/library").json()["skills"][0]["practice"]["week"] == 45


def test_find_a_time_offers_one_ghost_block(db, client, monkeypatch):
    _setup(db, monkeypatch, hour=7)
    skill = _skill(client)
    found = client.post(f"/api/v2/library/skills/{skill['id']}/find-time").json()
    assert found["found"] and found["status"] == "proposed"
    block = db.get(ProposedBlock, found["id"])
    assert (block.title, block.tags, block.source, block.created_by) == ("Practise Piano", "skill-1", "rule:practice", "Iris")
    assert block.end_at - block.start_at == timedelta(minutes=30) and "0 of 120 min this week" in block.reason
    again = client.post(f"/api/v2/library/skills/{skill['id']}/find-time").json()
    assert again["id"] == found["id"]  # never two waiting
    assert client.get("/api/v2/library").json()["skills"][0]["block"]["id"] == found["id"]
    client.delete(f"/api/v2/library/skills/{skill['id']}")
    db.refresh(block)
    assert block.status == "rejected" and client.get("/api/v2/library").json()["skills"] == []


def test_the_daily_rule_picks_the_skill_furthest_behind(db, client, monkeypatch):
    _setup(db, monkeypatch, hour=7)
    _skill(client)
    _skill(client, client_id="spanish", title="Spanish", area="Languages", minutes_week=70)
    _skill(client, client_id="none", title="No goal", minutes_week=0)
    client.put("/api/v2/library/practice", json={"client_id": "p", "skill": "piano", "minutes": 60})
    block = library.practice_job_run(db, at(7))
    assert block is not None and block.title == "Practise Spanish"
    assert library.practice_job_run(db, at(7)) is None  # one a day


def test_the_learning_list(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _skill(client)
    row = client.put("/api/v2/library/learning", json={"client_id": "l1", "skill": "piano", "kind": "course", "title": "Pianote basics",
                                                       "status": "doing", "percent": 30}).json()
    assert (row["skill_id"], row["percent"], row["status"]) == (1, 30, "doing")
    row = client.put("/api/v2/library/learning", json={"client_id": "l1", "skill": "piano", "kind": "course", "title": "Pianote basics",
                                                       "status": "done"}).json()
    assert row["percent"] == 100
    assert client.put("/api/v2/library/learning", json={"title": ""}).status_code == 422
    screen = client.get("/api/v2/library").json()
    assert [item["title"] for item in screen["learning"]] == ["Pianote basics"] and screen["kinds"][0]["key"] == "course"
    assert "Piano (level 0/10, 0 of 120 min this week; no checklist yet)" in library.chat_context(db)
