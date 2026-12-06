"""Phase 2 slice E: Comms. Channels Marcus sets up in the app, the content calendar, ideas from any room,
caption drafts from Clara, batch content days and visibility excursions."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app import ai, comms, crew_actions, crew_view
from app.api import common
from app.api.v2 import devices
from app.main import app
from app.models import (Contact, ContentChannel, ContentPost, CrewMember, NotificationSettings, Opportunity, Project, ProposedBlock,
                        Room, ScheduleSettings)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(NotificationSettings(timezone="Australia/Melbourne"))
        session.add(ScheduleSettings())
        session.add(CrewMember(id=2, name="Clara", role="Publicist", seat="comms_officer", home_room="comms"))
        session.add(Room(key="comms", name="Comms", crew_seat="comms_officer", crew_member_id=2, state="dimmed", modules='["setup"]'))
        session.commit()
        comms.seed(session)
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


def test_the_starting_channels_arrive_once_and_the_room_opens(db):
    names = [row.name for row in comms.channels(db)]
    assert names == ["Instagram", "YouTube", "Marcus Galic blog", "Flammington Studios blog"]
    assert [row.side for row in comms.channels(db)][-1] == "business"
    room = db.get(Room, "comms")
    assert (room.state, room.setup_status, json.loads(room.modules)) == ("on", "done", ["comms"])
    # Marcus dims it again and removes a channel: seeding again changes nothing.
    room.state = "dimmed"
    db.add(room)
    db.commit()
    comms.edit_channel(db, comms.channels(db)[1], {"status": "removed"})
    assert comms.seed(db) == {"channels_added": [], "room_opened": False}
    assert db.get(Room, "comms").state == "dimmed"
    assert len(comms.channels(db)) == 3


def test_channels_can_be_added_changed_reordered_paused_and_removed_from_the_app(client, db):
    for _ in range(2):  # resent from the offline queue: saved once
        screen = client.post("/api/v2/comms/channels", json={"name": "Newsletter", "kind": "newsletter", "side": "business",
                                                              "cadence": "monthly", "client_id": "phone-1"})
        assert screen.status_code == 201
    names = [row["name"] for row in screen.json()["channels"]]
    assert names.count("Newsletter") == 1 and names[-1] == "Newsletter"
    added = screen.json()["channels"][-1]
    assert added["cadence_label"] == "Monthly" and added["side"] == "business"

    renamed = client.patch(f"/api/v2/comms/channels/{added['id']}", json={"name": "Studio letter", "status": "paused"}).json()
    row = next(row for row in renamed["channels"] if row["id"] == added["id"])
    assert (row["name"], row["status"]) == ("Studio letter", "paused")
    assert client.patch(f"/api/v2/comms/channels/{added['id']}", json={"kind": "carrier pigeon"}).status_code == 422

    ids = [row["id"] for row in renamed["channels"]]
    reordered = client.put("/api/v2/comms/channels/order", json={"ids": [ids[-1], *ids[:-1]]}).json()
    assert reordered["channels"][0]["name"] == "Studio letter"

    # Removing hides it, but its posts keep their history.
    idea = comms.add_idea(db, "Launch note")
    comms.plan(db, idea, [added["id"]])
    gone = client.patch(f"/api/v2/comms/channels/{added['id']}", json={"status": "removed"}).json()
    assert added["id"] not in [row["id"] for row in gone["channels"]]
    assert gone["removed"] == [{"id": added["id"], "name": "Studio letter"}]
    assert db.get(ContentPost, idea.id).channel_id == added["id"]
    assert next(row for row in gone["calendar"] if row["id"] == idea.id)["channel"] == "Studio letter"
    back = client.patch(f"/api/v2/comms/channels/{added['id']}", json={"status": "active"}).json()
    assert added["id"] in [row["id"] for row in back["channels"]]


def test_ideas_come_from_any_room_and_one_idea_can_go_to_several_channels(client, db):
    project = Project(title="Bravado Score", status="active")
    db.add(project)
    db.commit()
    for _ in range(2):  # the same project flagged twice while waiting: one idea
        flagged = client.post("/api/v2/comms/ideas", json={"origin": f"project:{project.id}"})
        assert flagged.status_code == 201
    assert flagged.json()["title"] == "Bravado Score"
    typed = client.post("/api/v2/comms/ideas", json={"title": "Behind the scenes", "side": "business", "client_id": "c-9"}).json()
    assert client.post("/api/v2/comms/ideas", json={"title": "Behind the scenes", "client_id": "c-9"}).json()["id"] == typed["id"]
    assert client.post("/api/v2/comms/ideas", json={"title": "  "}).status_code == 422

    screen = client.get("/api/v2/comms").json()
    assert [row["title"] for row in screen["ideas"]] == ["Behind the scenes", "Bravado Score"]

    channels = {row["name"]: row["id"] for row in screen["channels"]}
    wanted = [channels["YouTube"], channels["Instagram"], channels["Marcus Galic blog"]]
    for _ in range(2):  # resent: still one post per channel
        planned = client.post(f"/api/v2/comms/posts/{flagged.json()['id']}/plan",
                              json={"channel_ids": wanted, "planned_on": "2026-12-12"}).json()
    group = [row for row in planned["calendar"] if row["title"] == "Bravado Score"]
    assert sorted(row["channel"] for row in group) == ["Instagram", "Marcus Galic blog", "YouTube"]
    assert {row["group_id"] for row in group} == {flagged.json()["id"]}
    youtube = next(row for row in group if row["channel"] == "YouTube")
    assert sorted(youtube["also_on"]) == ["Instagram", "Marcus Galic blog"]
    assert youtube["planned_on"] == "2026-12-12"
    assert [row["title"] for row in planned["ideas"]] == ["Behind the scenes"]


def test_a_post_moves_from_idea_to_posted_and_the_app_never_posts(client, db):
    idea = comms.add_idea(db, "New track teaser")
    instagram = comms.channels(db)[0]
    comms.plan(db, idea, [instagram.id], date(2026, 12, 9))
    for status in ("drafting", "ready"):
        screen = client.patch(f"/api/v2/comms/posts/{idea.id}", json={"status": status, "caption": "Soon."}).json()
        assert next(row for row in screen["calendar"] if row["id"] == idea.id)["status"] == status
    posted = client.patch(f"/api/v2/comms/posts/{idea.id}", json={"status": "posted", "post_url": "https://instagram.com/p/x"}).json()
    row = next(row for row in posted["calendar"] if row["id"] == idea.id)
    assert row["status"] == "posted" and row["posted_on"] and row["post_url"].endswith("/x")
    channel = next(row for row in posted["channels"] if row["id"] == instagram.id)
    assert channel["per_week"] == 2 and channel["last_posted_on"] == row["posted_on"]
    # Un-ticking clears the date; moving the date clears with null.
    again = client.patch(f"/api/v2/comms/posts/{idea.id}", json={"status": "ready", "planned_on": None}).json()
    row = next(row for row in again["calendar"] if row["id"] == idea.id)
    assert row["posted_on"] is None and row["planned_on"] is None
    assert client.patch(f"/api/v2/comms/posts/{idea.id}", json={"status": "viral"}).status_code == 422


def test_clara_writes_a_caption_draft_on_request(client, db, monkeypatch):
    idea = comms.add_idea(db, "Studio tour", side="business")
    comms.plan(db, idea, [comms.channels(db)[3].id])  # the Flammington Studios blog
    asked = {}

    async def fake(member, messages, tool_schemas=None, force_tool=None):
        asked["member"], asked["messages"] = member.name, messages
        return ai.Completion(text="A peek inside the studio. #flammington", tool_calls=[], provider="test", model="test")

    monkeypatch.setattr(ai, "complete", fake)
    screen = client.post(f"/api/v2/comms/posts/{idea.id}/caption").json()
    row = next(row for row in screen["calendar"] if row["id"] == idea.id)
    assert row["caption"].startswith("A peek") and row["status"] == "drafting"
    assert asked["member"] == "Clara" and "Flammington Studios" in asked["messages"][1]["content"]

    async def broken(*args, **kwargs):
        raise RuntimeError("model away")

    monkeypatch.setattr(ai, "complete", broken)
    assert client.post(f"/api/v2/comms/posts/{idea.id}/caption").status_code == 502
    assert db.get(ContentPost, idea.id).caption.startswith("A peek")  # the saved caption stays


def test_clara_can_suggest_an_idea_that_marcus_accepts(db):
    built = crew_actions._build_suggest_content_idea(db, {"title": "Year in review", "notes": "Five wins", "side": "personal",
                                                          "created_by": "Clara"})
    assert built["summary"] == "Idea for Comms: Year in review"
    card = crew_view.proposal(db, json.dumps(built["action"]))
    assert card["title"] == "Add an idea to Comms: Year in review" and card["lines"] == ["Five wins", "Personal"]
    assert db.exec(select(ContentPost).where(ContentPost.title == "Year in review")).first() is None  # nothing until approved
    crew_actions._apply_suggest_content_idea(db, built["action"]["arguments"])
    saved = db.exec(select(ContentPost).where(ContentPost.title == "Year in review")).one()
    assert (saved.status, saved.channel_id, saved.origin) == ("idea", None, "crew:Clara")
    assert "Year in review" in comms.chat_context(db, date(2026, 12, 6))


def test_visibility_excursions_come_from_the_shuttle(db):
    contact = Contact(name="Sam Lee", organisation="Melbourne Games Week")
    project = Project(title="Bravado Score", status="active")
    db.add(contact)
    db.add(project)
    db.commit()
    db.add(Opportunity(title="Games Week mixer", opportunity_type="event", event_date=date(2026, 12, 10), contact_id=contact.id,
                       project_id=project.id, fit_rationale="Studio leads attend. Good for meeting composers."))
    db.add(Opportunity(title="Podcast guest spot", opportunity_type="other", category="Podcast interview"))
    db.add(Opportunity(title="Senior designer", opportunity_type="job"))
    db.add(Opportunity(title="Last year's expo", opportunity_type="event", event_date=date(2026, 1, 1)))
    db.add(Opportunity(title="Closed panel", opportunity_type="panel", pipeline_stage="closed"))
    db.commit()
    found = comms.excursions(db, date(2026, 12, 6))
    assert [row["title"] for row in found] == ["Games Week mixer", "Podcast guest spot"]
    first = found[0]
    assert (first["reason"], first["who"], first["topic"]) == ("Studio leads attend.", "Sam Lee, Melbourne Games Week", "Bravado Score")


def test_a_content_day_is_offered_on_a_free_day_with_ideas_waiting_at_most_weekly(db):
    saturday = date(2026, 12, 12)
    now = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)  # Saturday 7am in Melbourne
    comms.add_idea(db, "One idea")
    assert comms.offer_content_day(db, saturday, now) is None  # one idea isn't a batch
    comms.add_idea(db, "Two ideas")
    block = comms.offer_content_day(db, saturday, now)
    assert block is not None and block.status == "proposed" and block.source == "rule:content_day"
    assert block.end_at - block.start_at == timedelta(minutes=120)
    assert "2 ideas waiting" in block.reason and block.created_by == "Clara"
    assert comms.content_day(db, now)["id"] == block.id
    assert comms.offer_content_day(db, saturday, now) is None  # one a week
    assert comms.offer_content_day(db, saturday + timedelta(days=1), now) is None
    assert len(db.exec(select(ProposedBlock)).all()) == 1


def test_the_carousel_line_shows_whats_next(db):
    today = date(2026, 12, 6)
    assert comms.glance(db, today)["line"] == "Nothing planned"
    comms.add_idea(db, "Waiting one")
    assert comms.glance(db, today)["line"] == "1 idea waiting"
    post = comms.add_idea(db, "Teaser")
    comms.plan(db, post, [comms.channels(db)[0].id], date(2026, 12, 8))
    glance = comms.glance(db, today)
    assert glance["line"] == "Next: Teaser" and glance["highlights"][0]["label"] == "Tue 8 Dec · Instagram"
