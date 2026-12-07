"""The Rec Room (Phase 5, slice G): what Marcus watches, plays, reads and listens to. Plain rules, no AI.

- The list: shows, films, games, books and podcasts he adds by hand. Now playing (with progress), up next, and history.
- "I've got 45 minutes": plain rules pick from the list by how long a sitting is, his energy (today's check-in) and the
  time of day. Picks for the usual lengths come with the screen, so it works offline.
- The release tracker: new films, seasons and games he'd be interested in, and existing ones he might like. Films and
  TV from TMDB, games from RAWG, each with a key Marcus makes himself (TMDB_API_KEY, RAWG_API_KEY in .env). Until then
  the tracker says what's missing and everything else works. Only titles and ids are sent, never anything about him.
  "Interested in" comes from his own list by plain rules: what he's finished and how he rated it, and the genres in
  those. Checked once a day; the answers are cached in `releasewatch`, so screens never wait on the network.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlmodel import Session, select

from . import day_context
from .models import CheckIn, RecItem, ReleaseWatch, Room

log = logging.getLogger(__name__)

ROOM = "rec"
KINDS = {"show": "Shows", "film": "Films", "game": "Games", "book": "Books", "podcast": "Podcasts"}
SITTING = {"show": 45, "film": 110, "game": 60, "book": 30, "podcast": 50}  # minutes, when he hasn't said
ANY_LENGTH = ("book", "podcast")  # you can stop these whenever, so they fit any stretch
STATUSES = ("want", "playing", "done", "dropped")
EFFORTS = ("easy", "focused")
PICK_MINUTES = (20, 30, 45, 60, 90, 120)
LOW_ENERGY = 2
LATE_HOUR = 21
HISTORY = 12
COMING_DAYS = 120
SHELF_SIZE = 8
CHECK_EVERY = timedelta(hours=20)

TMDB = "https://api.themoviedb.org/3"
RAWG = "https://api.rawg.io/api"
_last_check: datetime | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(session: Session, now: datetime | None = None) -> date:
    return (now or _now()).astimezone(day_context.zone_for(session)).date()


def seed(session: Session) -> bool:
    """Open the Rec Room the first time, like the Gym and the Quarters (D17). A room Marcus switched off stays off."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["rec"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


# ---------------------------------------------------------------- the list

def _words(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _int(value, low: int, high: int) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return max(low, min(high, number))


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _list(text: str) -> list:
    try:
        value = json.loads(text or "[]")
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def genre_names(text: str) -> list[str]:
    """Genres are plain names, or {id, name} once linked to TMDB or RAWG."""
    return [entry["name"] if isinstance(entry, dict) else str(entry) for entry in _list(text) if entry]


def items(session: Session, statuses: tuple[str, ...] | None = None) -> list[RecItem]:
    query = select(RecItem).where(RecItem.archived.is_(False))
    if statuses:
        query = query.where(RecItem.status.in_(statuses))
    return list(session.exec(query).all())


def _by_key(session: Session, data: dict) -> RecItem | None:
    row = session.get(RecItem, int(data["id"])) if data.get("id") else None
    if row is None and data.get("client_id"):
        row = session.exec(select(RecItem).where(RecItem.client_id == data["client_id"])).first()
    return row


def find(session: Session, key: str) -> RecItem | None:
    row = session.get(RecItem, int(key)) if key.isdigit() else None
    return row or session.exec(select(RecItem).where(RecItem.client_id == key)).first()


def _set_status(row: RecItem, status: str, today: date) -> None:
    if status == row.status:
        return
    row.status = status
    if status == "playing" and row.started_on is None:
        row.started_on = today
    if status == "done":
        row.finished_on = row.finished_on or today
        if row.percent is not None:
            row.percent = 100
    if status in ("want", "playing"):
        row.finished_on = None


def save_item(session: Session, data: dict, now: datetime | None = None) -> RecItem:
    """Marcus's own add or edit. The phone sends the whole record."""
    now = now or _now()
    today = _today(session, now)
    row = _by_key(session, data)
    if row is None:
        kind = data.get("kind") if data.get("kind") in KINDS else "show"
        row = RecItem(client_id=_words(data.get("client_id"), 120), kind=kind, room=ROOM, created_at=now,
                      sort=max((item.sort for item in items(session)), default=-1) + 1)
    title = _words(data.get("title"), 200)
    if not title and not row.title:
        raise ValueError("Say what it is")
    row.title = title or row.title
    if data.get("kind") in KINDS:
        if data["kind"] != row.kind:
            row.external = ""  # a different kind of thing: link it again
        row.kind = data["kind"]
    for name, low, high in (("minutes", 1, 600), ("episodes", 1, 500), ("season", 1, 100), ("episode", 1, 500),
                            ("percent", 0, 100), ("rating", 1, 5), ("year", 1900, 2100)):
        if name in data:
            setattr(row, name, _int(data[name], low, high))
    if "chapter" in data:
        row.chapter = _words(data["chapter"], 80)
    if data.get("effort") in EFFORTS:
        row.effort = data["effort"]
    if "genres" in data and isinstance(data["genres"], list) and not row.external:
        row.genres = json.dumps([_words(name, 40) for name in data["genres"] if _words(name, 40)][:8])
    if "notes" in data:
        row.notes = str(data["notes"] or "")[:1000].strip()
    if data.get("status") in STATUSES:
        _set_status(row, data["status"], today)
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def next_up(session: Session, row: RecItem, now: datetime | None = None) -> RecItem:
    """'Watched it': on to the next episode (a new season after the last one he gave), or the next podcast episode.
    Starts it playing if it wasn't."""
    now = now or _now()
    if row.kind not in ("show", "podcast"):
        raise ValueError("Only shows and podcasts have episodes")
    _set_status(row, "playing", _today(session, now))
    row.season = row.season or (1 if row.kind == "show" else None)
    row.episode = (row.episode or 0) + 1
    if row.kind == "show" and row.episodes and row.episode > row.episodes:
        row.season, row.episode = (row.season or 1) + 1, 1
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def finish(session: Session, row: RecItem, rating: int | None = None, now: datetime | None = None) -> RecItem:
    """Marcus finished it: into history, with his rating (which shapes what the tracker looks for)."""
    now = now or _now()
    _set_status(row, "done", _today(session, now))
    if rating is not None:
        row.rating = _int(rating, 1, 5)
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def progress_words(row: RecItem) -> str:
    if row.kind == "show" and row.episode:
        return f"S{row.season or 1} E{row.episode}" + (f" of {row.episodes}" if row.episodes else "")
    if row.kind == "podcast" and row.episode:
        return f"Episode {row.episode}"
    if row.chapter:
        return row.chapter if row.chapter[:1].isalpha() else f"Chapter {row.chapter}"
    if row.percent is not None and row.status == "playing":
        return f"{row.percent}%"
    return ""


def sitting(row: RecItem) -> int:
    return row.minutes or SITTING.get(row.kind, 45)


def item_json(row: RecItem) -> dict:
    return {"id": row.id, "client_id": row.client_id, "kind": row.kind, "title": row.title, "status": row.status,
            "minutes": row.minutes, "sitting": sitting(row), "episodes": row.episodes, "season": row.season, "episode": row.episode,
            "percent": row.percent, "chapter": row.chapter, "effort": row.effort, "rating": row.rating,
            "genres": genre_names(row.genres), "year": row.year, "linked": bool(row.external),
            "started_on": row.started_on.isoformat() if row.started_on else None,
            "finished_on": row.finished_on.isoformat() if row.finished_on else None,
            "notes": row.notes, "progress": progress_words(row)}


# ---------------------------------------------------------------- "I've got 45 minutes"

def energy_today(session: Session, now: datetime | None = None) -> int | None:
    now = now or _now()
    zone = day_context.zone_for(session)
    row = session.exec(select(CheckIn).order_by(CheckIn.created_at.desc())).first()
    if row is None:
        return None
    made = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc)
    return row.energy if made.astimezone(zone).date() == now.astimezone(zone).date() else None


def pick(session: Session, minutes: int, now: datetime | None = None, count: int = 3) -> list[dict]:
    """What fits: now playing first (pick up where he left off), then up next in his order. A sitting has to fit the
    time (books and podcasts fit any stretch). Low energy today, or late in the evening, leaves out focused ones."""
    now = now or _now()
    energy = energy_today(session, now)
    late = now.astimezone(day_context.zone_for(session)).hour >= LATE_HOUR
    gentle = (energy is not None and energy <= LOW_ENERGY) or late
    playing = sorted(items(session, ("playing",)), key=lambda row: row.updated_at, reverse=True)
    wanted = sorted(items(session, ("want",)), key=lambda row: (row.sort, row.id or 0))
    found = []
    for row in playing + wanted:
        if gentle and row.effort == "focused":
            continue
        if row.kind not in ANY_LENGTH and sitting(row) > minutes:
            continue
        found.append(row)
        if len(found) == count:
            break
    return [{**item_json(row), "why": _why(row, minutes, gentle, energy)} for row in found]


def _why(row: RecItem, minutes: int, gentle: bool, energy: int | None) -> str:
    bits = []
    if row.status == "playing":
        progress = progress_words(row)
        bits.append(f"Pick up at {progress}" if progress else "Pick up where you left off")
    if row.kind in ANY_LENGTH:
        bits.append(f"{minutes} min of it")
    else:
        bits.append(f"{sitting(row)} min")
    if gentle and row.effort == "easy":
        bits.append("an easy one" if energy is not None and energy <= LOW_ENERGY else "easy for late")
    return " · ".join(bits)


# ---------------------------------------------------------------- what he likes (plain rules)

def interests(session: Session) -> dict[str, list[tuple[object, str]]]:
    """Top genres by family (tmdb for films and shows, rawg for games), weighted by how he rated what he finished:
    5 or 4 counts 2, 3 or no rating counts 1, 2 or 1 counts -1; something playing counts 1."""
    weights: dict[str, Counter] = {"tmdb": Counter(), "rawg": Counter()}
    names: dict[tuple[str, object], str] = {}
    for row in items(session, ("playing", "done")):
        family = "rawg" if row.kind == "game" else "tmdb" if row.kind in ("film", "show") else None
        if family is None:
            continue
        weight = 1 if row.status == "playing" or row.rating in (None, 3) else 2 if row.rating >= 4 else -1
        for entry in _list(row.genres):
            key = entry.get("id") if isinstance(entry, dict) else str(entry).lower()
            names[(family, key)] = entry.get("name") if isinstance(entry, dict) else str(entry)
            weights[family][key] += weight
    return {family: [(key, names[(family, key)]) for key, weight in counter.most_common(3) if weight > 0]
            for family, counter in weights.items()}


# ---------------------------------------------------------------- the release tracker (TMDB and RAWG)

def tmdb_key() -> str:
    return os.getenv("TMDB_API_KEY", "").strip()


def rawg_key() -> str:
    return os.getenv("RAWG_API_KEY", "").strip()


def missing_keys() -> list[str]:
    return [name for name, key in (("TMDB", tmdb_key()), ("RAWG", rawg_key())) if not key]


def _get_json(url: str, params: dict, headers: dict | None = None) -> dict:
    """One GET. Only titles, ids, dates and genre ids go in `params`."""
    with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
        response = client.get(url, params=params, headers=headers or {})
        response.raise_for_status()
        return response.json()


def _tmdb(path: str, **params) -> dict:
    key = tmdb_key()
    if key.startswith("eyJ"):  # a v4 read access token
        return _get_json(f"{TMDB}{path}", params, {"Authorization": f"Bearer {key}"})
    return _get_json(f"{TMDB}{path}", {**params, "api_key": key})


def _rawg(path: str, **params) -> dict:
    return _get_json(f"{RAWG}{path}", {**params, "key": rawg_key()})


def _year(text) -> int | None:
    return int(str(text)[:4]) if text and str(text)[:4].isdigit() else None


def link(session: Session, row: RecItem) -> bool:
    """Find the item on TMDB or RAWG by its title (and year), and keep its id, genres and length."""
    if row.external or row.kind not in ("film", "show", "game"):
        return False
    if row.kind == "game":
        if not rawg_key():
            return False
        found = (_rawg("/games", search=row.title, page_size=1).get("results") or [None])[0]
        if not found:
            return False
        row.external = f"rawg:{found['id']}"
        row.genres = json.dumps([{"id": g["id"], "name": g["name"]} for g in found.get("genres") or []][:6])
        row.year = row.year or _year(found.get("released"))
    else:
        if not tmdb_key():
            return False
        media = "movie" if row.kind == "film" else "tv"
        params = {"query": row.title}
        if row.year:
            params["year" if media == "movie" else "first_air_date_year"] = row.year
        found = (_tmdb(f"/search/{media}", **params).get("results") or [None])[0]
        if not found:
            return False
        detail = _tmdb(f"/{media}/{found['id']}")
        row.external = f"tmdb:{media}:{found['id']}"
        row.genres = json.dumps([{"id": g["id"], "name": g["name"]} for g in detail.get("genres") or []][:6])
        row.year = row.year or _year(detail.get("release_date") or detail.get("first_air_date"))
        if media == "movie" and detail.get("runtime") and not row.minutes:
            row.minutes = int(detail["runtime"])
        if media == "tv" and detail.get("episode_run_time") and not row.minutes:
            row.minutes = int(detail["episode_run_time"][0])
    row.updated_at = _now()
    session.add(row)
    session.commit()
    return True


def _keep(session: Session, found: dict, seen: set[str], now: datetime) -> None:
    """Upsert one finding. What he added or said 'not for me' to keeps its state; nothing on his list is offered."""
    if found["external"] in seen:
        return
    seen.add(found["external"])
    row = session.exec(select(ReleaseWatch).where(ReleaseWatch.external == found["external"])).first()
    if row is None:
        row = ReleaseWatch(external=found["external"], room=ROOM, created_at=now)
    for name in ("kind", "title", "shelf", "release_on", "reason", "year", "minutes"):
        setattr(row, name, found.get(name))
    row.genres = json.dumps(found.get("genres") or [])
    row.checked_at = row.updated_at = now
    session.add(row)


def _tmdb_entry(result: dict, media: str, shelf: str, reason: str) -> dict:
    when = result.get("release_date") or result.get("first_air_date")
    return {"external": f"tmdb:{media}:{result['id']}", "kind": "film" if media == "movie" else "show",
            "title": _words(result.get("title") or result.get("name"), 200), "shelf": shelf, "release_on": _date(when),
            "reason": reason[:200], "year": _year(when), "minutes": None, "genres": []}


def _rawg_entry(result: dict, shelf: str, reason: str) -> dict:
    return {"external": f"rawg:{result['id']}", "kind": "game", "title": _words(result.get("name"), 200), "shelf": shelf,
            "release_on": _date(result.get("released")), "reason": reason[:200], "year": _year(result.get("released")),
            "minutes": None, "genres": [g["name"] for g in result.get("genres") or []][:4]}


def check(session: Session, now: datetime | None = None, force: bool = False) -> dict:
    """The daily check: link what isn't linked yet, then look for new seasons of his shows, new films and games in the
    genres he likes, and existing ones like what he rated highly. Safe to repeat; a network hiccup keeps the last answers."""
    global _last_check
    now = now or _now()
    if not force and _last_check and now - _last_check < CHECK_EVERY:
        return {"checked": False, "why": "Checked recently"}
    if not tmdb_key() and not rawg_key():
        return {"checked": False, "why": "No keys yet"}
    _last_check = now
    today = _today(session, now)
    mine = {row.external for row in items(session) if row.external}
    seen = set(mine)
    found = 0
    try:
        for row in items(session, ("want", "playing", "done")):
            link(session, row)
        mine = {row.external for row in items(session) if row.external}
        seen |= mine
        liked = interests(session)
        if tmdb_key():
            for row in items(session, ("playing", "done", "want")):
                if not row.external.startswith("tmdb:tv:"):
                    continue
                detail = _tmdb(f"/tv/{row.external.split(':')[2]}")
                upcoming = detail.get("next_episode_to_air") or {}
                when = _date(upcoming.get("air_date"))
                if when and when >= today and upcoming.get("episode_number") == 1:
                    entry = {"external": f"{row.external}:s{upcoming.get('season_number')}", "kind": "show",
                             "title": f"{row.title}: season {upcoming.get('season_number')}", "shelf": "coming", "release_on": when,
                             "reason": f"A new season of {row.title}", "year": when.year, "minutes": row.minutes, "genres": []}
                    _keep(session, entry, seen, now)
                    found += 1
            genres = [key for key, _ in liked["tmdb"] if isinstance(key, int)]
            if genres:
                names = " and ".join(name for _, name in liked["tmdb"][:2])
                results = _tmdb("/discover/movie", with_genres="|".join(map(str, genres)), sort_by="popularity.desc",
                                **{"primary_release_date.gte": today.isoformat(),
                                   "primary_release_date.lte": (today + timedelta(days=COMING_DAYS)).isoformat()}).get("results") or []
                for result in results[:5]:
                    _keep(session, _tmdb_entry(result, "movie", "coming", f"New, and you like {names}"), seen, now)
                    found += 1
            for row in sorted((r for r in items(session, ("done",)) if r.external.startswith("tmdb:") and (r.rating or 0) >= 4),
                              key=lambda r: (-(r.rating or 0), r.finished_on or date.min))[:3]:
                media, ident = row.external.split(":")[1:3]
                for result in (_tmdb(f"/{media}/{ident}/recommendations").get("results") or [])[:3]:
                    _keep(session, _tmdb_entry(result, media, "like", f"Because you liked {row.title}"), seen, now)
                    found += 1
        if rawg_key():
            genres = [key for key, _ in liked["rawg"] if isinstance(key, int)]
            if genres:
                names = " and ".join(name for _, name in liked["rawg"][:2])
                ids = ",".join(map(str, genres))
                coming = _rawg("/games", genres=ids, ordering="-added", page_size=5,
                               dates=f"{today.isoformat()},{(today + timedelta(days=COMING_DAYS)).isoformat()}").get("results") or []
                for result in coming:
                    _keep(session, _rawg_entry(result, "coming", f"New, and you like {names}"), seen, now)
                    found += 1
                best = _rawg("/games", genres=ids, ordering="-rating", metacritic="80,100", page_size=5).get("results") or []
                for result in best:
                    _keep(session, _rawg_entry(result, "like", f"Well rated, and you like {names}"), seen, now)
                    found += 1
        session.commit()
    except Exception as exc:
        session.rollback()
        log.info("Release check stopped early (%s)", type(exc).__name__)
        return {"checked": False, "why": "The check didn't finish; it'll try again tomorrow"}
    return {"checked": True, "found": found}


async def releases_job() -> None:
    """Once a day (scheduler)."""
    from .db import engine
    with Session(engine) as session:
        result = await asyncio.to_thread(check, session)
        if result.get("checked"):
            log.info("Rec Room releases checked (%s found)", result.get("found"))


def releases(session: Session, today: date) -> dict:
    rows = session.exec(select(ReleaseWatch).where(ReleaseWatch.state == "new")).all()
    mine = {row.external for row in items(session) if row.external}
    mine_titles = {row.title.lower() for row in items(session)}
    rows = [row for row in rows if row.external not in mine and row.title.lower() not in mine_titles]
    coming = sorted((row for row in rows if row.shelf == "coming" and (row.release_on is None or row.release_on >= today - timedelta(days=7))),
                    key=lambda row: row.release_on or date.max)[:SHELF_SIZE]
    like = sorted((row for row in rows if row.shelf == "like"), key=lambda row: row.checked_at, reverse=True)[:SHELF_SIZE]
    checked = max((row.checked_at for row in rows), default=None)
    return {"missing": missing_keys(), "coming": [release_json(row, today) for row in coming],
            "like": [release_json(row, today) for row in like], "checked_at": checked.isoformat() if checked else None}


def release_json(row: ReleaseWatch, today: date) -> dict:
    when = ""
    if row.release_on:
        days = (row.release_on - today).days
        when = ("Out now" if days <= 0 else "Tomorrow" if days == 1 else f"In {days} days" if days < 14
                else f"{row.release_on.day} {row.release_on.strftime('%b %Y')}") if row.shelf == "coming" else str(row.year or "")
    return {"id": row.id, "kind": row.kind, "title": row.title, "shelf": row.shelf, "when": when, "reason": row.reason,
            "genres": _list(row.genres) if row.genres else []}


def add_release(session: Session, row: ReleaseWatch, now: datetime | None = None) -> RecItem:
    """'Add to list': it goes on up next, already linked. Safe to repeat."""
    now = now or _now()
    external = row.external if row.external.count(":") <= 2 else ":".join(row.external.split(":")[:3])  # a season → the show
    item = session.exec(select(RecItem).where(RecItem.external == external, RecItem.archived.is_(False))).first()
    if item is None:
        title = row.title.split(": season")[0] if row.external != external else row.title
        item = RecItem(kind=row.kind, title=title, external=external, year=row.year, minutes=row.minutes, room=ROOM,
                       genres=json.dumps(row.genres and _list(row.genres) or []), created_at=now, updated_at=now, source="rule:releases",
                       sort=max((other.sort for other in items(session)), default=-1) + 1)
        session.add(item)
    row.state, row.updated_at = "added", now
    session.add(row)
    session.commit()
    session.refresh(item)
    return item


def not_for_me(session: Session, row: ReleaseWatch, now: datetime | None = None) -> None:
    row.state, row.updated_at = "not_for_me", now or _now()
    session.add(row)
    session.commit()


# ---------------------------------------------------------------- the screen, the carousel and chat

def screen(session: Session, now: datetime | None = None) -> dict:
    now = now or _now()
    today = _today(session, now)
    playing = sorted(items(session, ("playing",)), key=lambda row: row.updated_at, reverse=True)
    wanted = sorted(items(session, ("want",)), key=lambda row: (row.sort, row.id or 0))
    done = sorted(items(session, ("done",)), key=lambda row: (row.finished_on or date.min, row.updated_at), reverse=True)
    energy = energy_today(session, now)
    return {
        "date": today.isoformat(),
        "playing": [item_json(row) for row in playing],
        "next": [item_json(row) for row in wanted],
        "history": [item_json(row) for row in done[:HISTORY]],
        "kinds": [{"key": key, "label": label, "minutes": SITTING[key]} for key, label in KINDS.items()],
        "picks": [{"minutes": minutes, "rows": pick(session, minutes, now)} for minutes in PICK_MINUTES],
        "gentle": (energy is not None and energy <= LOW_ENERGY) or now.astimezone(day_context.zone_for(session)).hour >= LATE_HOUR,
        "releases": releases(session, today),
        "generated_at": now.isoformat(),
    }


def glance(session: Session) -> dict:
    playing = sorted(items(session, ("playing",)), key=lambda row: row.updated_at, reverse=True)
    wanted = items(session, ("want",))
    if playing:
        top = playing[0]
        return {"line": f"Now playing: {top.title}", "detail": progress_words(top) or f"{len(wanted)} up next",
                "badge": 0, "highlights": [{"label": progress_words(row) or KINDS[row.kind][:-1], "value": row.title,
                                            "symbol": "play.circle.fill", "progress": (row.percent or 0) / 100 if row.percent else None,
                                            "cents": None} for row in playing[:3]]}
    return {"line": f"{len(wanted)} up next" if wanted else "Nothing on the list",
            "detail": f"Next: {sorted(wanted, key=lambda r: (r.sort, r.id or 0))[0].title}" if wanted else "Add shows, films, games and books",
            "badge": 0, "highlights": []}


def chat_context(session: Session) -> str:
    today = _today(session)
    playing = "; ".join(f"{row.title} ({KINDS[row.kind][:-1].lower()}{', ' + progress_words(row) if progress_words(row) else ''})"
                        for row in items(session, ("playing",))[:8]) or "nothing"
    wanted = ", ".join(row.title for row in sorted(items(session, ("want",)), key=lambda r: (r.sort, r.id or 0))[:10]) or "nothing"
    done = sorted(items(session, ("done",)), key=lambda row: row.finished_on or date.min, reverse=True)[:8]
    finished = "; ".join(f"{row.title}{f' ({row.rating}/5)' if row.rating else ''}" for row in done) or "nothing yet"
    shelf = releases(session, today)
    coming = "; ".join(f"{row['title']} ({row['when']})" for row in shelf["coming"][:5]) or "nothing found yet"
    like = "; ".join(f"{row['title']} ({row['reason']})" for row in shelf["like"][:5]) or "nothing found yet"
    keys = f" The tracker is missing a key for {', '.join(shelf['missing'])} (Marcus adds it to .env himself)." if shelf["missing"] else ""
    return (f"Rec Room. Now playing: {playing}. Up next: {wanted}. Recently finished: {finished}. "
            f"Coming up: {coming}. He might like: {like}.{keys}")
