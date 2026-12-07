"""Phase 5 slice G: the Rec Room (now playing, up next, history, 'I've got N minutes', the release tracker)."""
import json

from sqlmodel import select

from app import day_context, rec
from app.models import CheckIn, RecItem, ReleaseWatch, Room
from tests.test_gym import MEL, TODAY, at
from tests.test_wardrobe import client, db  # noqa: F401


def _setup(db, monkeypatch, hour=19):
    monkeypatch.setattr(day_context, "zone_for", lambda session: MEL)
    monkeypatch.setattr(rec, "_now", lambda: at(hour))
    monkeypatch.setattr(rec, "_last_check", None)
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    monkeypatch.delenv("RAWG_API_KEY", raising=False)


def _add(client, **body):
    return client.put("/api/v2/rec/items", json=body).json()


def test_seed_opens_the_rec_room_once(db):
    assert rec.seed(db) is True
    room = db.get(Room, "rec")
    assert (room.state, room.setup_status) == ("on", "done")
    assert rec.seed(db) is False


def test_shows_move_on_an_episode_and_a_season(db, client, monkeypatch):
    _setup(db, monkeypatch)
    show = _add(client, client_id="s1", kind="show", title="Severance", episodes=3, season=1, episode=2)
    assert show["status"] == "want" and show["sitting"] == 45
    _add(client, client_id="s1", kind="show", title="Severance", episodes=3, season=1, episode=2)  # repeat is harmless
    assert len(db.exec(select(RecItem)).all()) == 1
    moved = client.post(f"/api/v2/rec/items/{show['id']}/next").json()
    assert (moved["status"], moved["progress"], moved["started_on"]) == ("playing", "S1 E3 of 3", TODAY.isoformat())
    moved = client.post("/api/v2/rec/items/s1/next").json()
    assert moved["progress"] == "S2 E1 of 3"
    film = _add(client, kind="film", title="Arrival")
    assert client.post(f"/api/v2/rec/items/{film['id']}/next").status_code == 422
    done = client.post(f"/api/v2/rec/items/{film['id']}/finish", json={"rating": 5}).json()
    assert (done["status"], done["rating"], done["finished_on"]) == ("done", 5, TODAY.isoformat())
    assert client.put("/api/v2/rec/items", json={"title": " "}).status_code == 422
    screen = client.get("/api/v2/rec").json()
    assert [row["title"] for row in screen["playing"]] == ["Severance"]
    assert [row["title"] for row in screen["history"]] == ["Arrival"]
    assert client.get("/api/v2/screens/rooms/rec").status_code in (200, 404)
    client.delete(f"/api/v2/rec/items/{film['id']}")
    assert client.get("/api/v2/rec").json()["history"] == []
    assert rec.glance(db)["line"] == "Now playing: Severance"


def test_picks_fit_the_time_and_go_gentle(db, client, monkeypatch):
    _setup(db, monkeypatch)
    _add(client, kind="film", title="Dune", minutes=155, effort="focused")
    _add(client, kind="show", title="Bluey", minutes=8)
    _add(client, kind="show", title="The Bear", minutes=30, effort="focused")
    _add(client, kind="book", title="Piranesi")
    playing = _add(client, kind="game", title="Balatro", minutes=40, status="playing")
    screen = client.get("/api/v2/rec").json()
    thirty = next(row["rows"] for row in screen["picks"] if row["minutes"] == 30)
    assert [row["title"] for row in thirty] == ["Bluey", "The Bear", "Piranesi"]  # Balatro needs 40
    forty_five = next(row["rows"] for row in screen["picks"] if row["minutes"] == 45)
    assert forty_five[0]["title"] == "Balatro" and forty_five[0]["why"].startswith("Pick up where you left off")
    assert not screen["gentle"]
    db.add(CheckIn(mood=3, energy=1, created_at=at(8)))
    db.commit()
    gentle = client.get("/api/v2/rec").json()
    assert gentle["gentle"]
    thirty = next(row["rows"] for row in gentle["picks"] if row["minutes"] == 30)
    assert [row["title"] for row in thirty] == ["Bluey", "Piranesi"]  # The Bear is focused
    assert "an easy one" in thirty[0]["why"]
    assert playing["status"] == "playing"


def _fake_web(calls):
    def get(url, params, headers=None):
        calls.append((url, dict(params)))
        path = url.split("themoviedb.org/3", 1)[-1] if "themoviedb" in url else url.split("rawg.io/api", 1)[-1]
        if path == "/search/tv":
            return {"results": [{"id": 95396, "name": "Severance"}]}
        if path == "/search/movie":
            return {"results": [{"id": 329865, "title": "Arrival"}]}
        if path == "/tv/95396":
            return {"genres": [{"id": 18, "name": "Drama"}], "first_air_date": "2022-02-18", "episode_run_time": [50],
                    "next_episode_to_air": {"air_date": "2027-01-16", "season_number": 3, "episode_number": 1}}
        if path == "/movie/329865":
            return {"genres": [{"id": 878, "name": "Science Fiction"}], "release_date": "2016-11-10", "runtime": 116}
        if path == "/discover/movie":
            return {"results": [{"id": 1, "title": "Big New Space Film", "release_date": "2026-12-26"}]}
        if path == "/movie/329865/recommendations":
            return {"results": [{"id": 2, "title": "Contact", "release_date": "1997-07-11"},
                                {"id": 329865, "title": "Arrival", "release_date": "2016-11-10"}]}
        if path == "/games" and params.get("search"):
            return {"results": [{"id": 3498, "name": "Grand Theft Auto V", "released": "2013-09-17",
                                 "genres": [{"id": 4, "name": "Action"}]}]}
        if path == "/games" and params.get("dates"):
            return {"results": [{"id": 9, "name": "New Action Game", "released": "2027-02-01", "genres": [{"id": 4, "name": "Action"}]}]}
        if path == "/games":
            return {"results": [{"id": 10, "name": "Old Classic", "released": "2015-05-19", "genres": [{"id": 4, "name": "Action"}]}]}
        raise AssertionError(path)
    return get


def test_the_release_tracker_finds_seasons_and_things_he_might_like(db, client, monkeypatch):
    _setup(db, monkeypatch)
    assert client.get("/api/v2/rec").json()["releases"]["missing"] == ["TMDB", "RAWG"]
    assert rec.check(db)["why"] == "No keys yet"
    monkeypatch.setenv("TMDB_API_KEY", "abc")
    monkeypatch.setenv("RAWG_API_KEY", "def")
    calls = []
    monkeypatch.setattr(rec, "_get_json", _fake_web(calls))
    _add(client, kind="show", title="Severance", status="playing", notes="private note")
    film = _add(client, kind="film", title="Arrival")
    client.post(f"/api/v2/rec/items/{film['id']}/finish", json={"rating": 5})
    game = _add(client, kind="game", title="GTA V")
    client.post(f"/api/v2/rec/items/{game['id']}/finish", json={"rating": 4})
    result = client.post("/api/v2/rec/releases/check").json()
    assert result["checked"] is True
    sent = json.dumps(calls)
    assert "private note" not in sent  # only titles and ids leave the house
    severance = db.exec(select(RecItem).where(RecItem.title == "Severance")).one()
    assert (severance.external, severance.minutes) == ("tmdb:tv:95396", 50)
    shelves = result["screen"]["releases"]
    assert [row["title"] for row in shelves["coming"]] == ["Big New Space Film", "Severance: season 3", "New Action Game"]
    assert shelves["coming"][0]["when"] == "26 Dec 2026"
    assert {row["title"] for row in shelves["like"]} == {"Contact", "Old Classic"}  # Arrival is his already
    assert rec.check(db)["why"] == "Checked recently"
    season = shelves["coming"][1]
    added = client.post(f"/api/v2/rec/releases/{season['id']}/add").json()
    assert added["title"] == "Severance"  # the season is the show he already has
    contact = next(row for row in shelves["like"] if row["title"] == "Contact")
    new = client.post(f"/api/v2/rec/releases/{contact['id']}/add").json()
    assert (new["title"], new["status"], new["linked"]) == ("Contact", "want", True)
    client.post(f"/api/v2/rec/releases/{contact['id']}/add")  # safe to repeat
    assert len(db.exec(select(RecItem).where(RecItem.title == "Contact")).all()) == 1
    classic = next(row for row in shelves["like"] if row["title"] == "Old Classic")
    client.post(f"/api/v2/rec/releases/{classic['id']}/not-for-me")
    shelves = client.get("/api/v2/rec").json()["releases"]
    assert [row["title"] for row in shelves["like"]] == []
    assert "Severance: season 3" not in [row["title"] for row in shelves["coming"]]
    assert db.get(ReleaseWatch, classic["id"]).state == "not_for_me"


def test_a_network_hiccup_keeps_the_last_answers(db, client, monkeypatch):
    _setup(db, monkeypatch)
    monkeypatch.setenv("TMDB_API_KEY", "eyJtoken")
    seen = []

    def broken(url, params, headers=None):
        seen.append(headers)
        raise OSError("offline")
    monkeypatch.setattr(rec, "_get_json", broken)
    _add(client, kind="film", title="Arrival")
    assert rec.check(db, force=True)["checked"] is False
    assert seen[0] == {"Authorization": "Bearer eyJtoken"}  # a v4 token goes in the header
    assert client.get("/api/v2/rec").status_code == 200


def test_chat_context_reads_the_lists(db, client, monkeypatch):
    _setup(db, monkeypatch)
    show = _add(client, kind="show", title="Severance")
    client.post(f"/api/v2/rec/items/{show['id']}/next")
    _add(client, kind="book", title="Piranesi")
    text = rec.chat_context(db)
    assert "Now playing: Severance (show, S1 E1)" in text and "Up next: Piranesi" in text and "TMDB, RAWG" in text
