"""Comms (Phase 2, slice E): the channels Marcus posts to, the content calendar and the ideas inbox.

Plain rules run all of it (core principle 1). The only AI is a caption draft from Clara, on request, within the caps.
The app never posts: Marcus posts outside it and ticks a post as posted.
- Channels are rows Marcus adds, renames, reorders, pauses or removes in the Comms room. Removing hides one;
  its posts keep their history.
- A post without a channel is an idea in the inbox. Planning it for several channels makes one post per channel,
  sharing a group_id.
- A batch content day: on a free creative day with ideas waiting, a ghost block offers a content session (at most one a week).
- Visibility excursions are open Shuttle opportunities of the "be seen" kind: events, press, podcasts, showcases.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from . import ai, crew_life, day_context, schedule, shuttle
from .models import (Contact, ContentChannel, ContentPost, CrewMember, Opportunity, Project, ProjectTask, ProposedBlock, Room,
                     UserProfile)

ROOM = "comms"
SEAT = "comms_officer"
KINDS = {"social": "Social", "video": "Video", "blog": "Blog", "newsletter": "Newsletter", "other": "Other"}
SIDES = {"personal": "Personal", "business": "Flammington Studios"}
CADENCES = {"": "No target", "daily": "Daily", "three_weekly": "3 a week", "twice_weekly": "2 a week", "weekly": "Weekly",
            "fortnightly": "Fortnightly", "monthly": "Monthly"}
# Posts a week each cadence asks for, to show "1 of 2 this week" without any pressure.
PER_WEEK = {"daily": 7, "three_weekly": 3, "twice_weekly": 2, "weekly": 1}
CHANNEL_STATES = ("active", "paused", "removed")
STATUSES = ("idea", "drafting", "ready", "posted", "dismissed")
WAITING = ("idea", "drafting")  # an idea still to be made: what a content day is for
RECENT_POSTED_DAYS = 14

# The starting set, while the wider digital rebuild is still being decided. Added once; Marcus changes them from the app.
STARTER_CHANNELS = (
    {"name": "Instagram", "kind": "social", "side": "personal", "cadence": "twice_weekly"},
    {"name": "YouTube", "kind": "video", "side": "personal", "cadence": "monthly"},
    {"name": "Marcus Galic blog", "kind": "blog", "side": "personal", "cadence": "monthly"},
    {"name": "Flammington Studios blog", "kind": "blog", "side": "business", "cadence": "monthly"},
)

# Opportunity words that mean "a chance to be seen" rather than paid work.
VISIBILITY = re.compile(r"network|press|interview|podcast|showcase|event|festival|conference|panel|talk|exhibit|meetup|"
                        r"award|screening|launch|expo|convention|mixer|media", re.IGNORECASE)

CONTENT_DAY_TAG = "content-day"
CONTENT_DAY_MINUTES = 120
CONTENT_DAY_MIN_IDEAS = 2
CONTENT_DAY_LOOKAHEAD = 7
NOT_CREATIVE_DAYS = {"sick", "family", "low_energy"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


# ---------------------------------------------------------------- set-up

def seed(session: Session) -> dict:
    """Add the starting channels once, and open the Comms room the first time. Never overwrites Marcus's choices."""
    added = []
    if session.exec(select(ContentChannel.id)).first() is None:
        for position, starter in enumerate(STARTER_CHANNELS):
            session.add(ContentChannel(**starter, position=position, room=ROOM, track="creative", source="seed"))
            added.append(starter["name"])
    room = session.get(Room, ROOM)
    opened = False
    if room is not None and room.setup_status == "not_started" and json.loads(room.modules or "[]") == ["setup"]:
        room.modules, room.setup_status, room.updated_at = json.dumps(["comms"]), "done", _now()
        if room.state == "dimmed":
            room.state = "on"
        session.add(room)
        opened = True
    session.commit()
    return {"channels_added": added, "room_opened": opened}


def clara(session: Session) -> CrewMember | None:
    """The Comms officer, if seated."""
    room = session.get(Room, ROOM)
    member = session.get(CrewMember, room.crew_member_id) if room and room.crew_member_id else None
    if member is None or not member.active:
        member = session.exec(select(CrewMember).where(CrewMember.seat == SEAT, CrewMember.active.is_(True))).first()
    return member


# ---------------------------------------------------------------- channels

def channels(session: Session, include_removed: bool = False) -> list[ContentChannel]:
    query = select(ContentChannel).order_by(ContentChannel.position, ContentChannel.id)
    if not include_removed:
        query = query.where(ContentChannel.status != "removed")
    return list(session.exec(query).all())


def _check_channel(values: dict) -> None:
    if "kind" in values and values["kind"] not in KINDS:
        raise ValueError("Choose social, video, blog, newsletter or other.")
    if "side" in values and values["side"] not in SIDES:
        raise ValueError("Choose personal or business.")
    if "cadence" in values and values["cadence"] not in CADENCES:
        raise ValueError("Choose how often you'd like to post.")
    if "status" in values and values["status"] not in CHANNEL_STATES:
        raise ValueError("Choose active, paused or removed.")
    if "name" in values and not str(values["name"]).strip():
        raise ValueError("Give the channel a name.")


def add_channel(session: Session, name: str, kind: str = "social", side: str = "personal", link: str = "", cadence: str = "",
                client_id: str = "") -> ContentChannel:
    """Add a channel at the end. Resending the same phone id returns the one already saved."""
    if client_id:
        existing = session.exec(select(ContentChannel).where(ContentChannel.client_id == client_id)).first()
        if existing:
            return existing
    _check_channel({"name": name, "kind": kind, "side": side, "cadence": cadence})
    last = session.exec(select(ContentChannel).order_by(ContentChannel.position.desc())).first()
    channel = ContentChannel(name=name.strip()[:80], kind=kind, side=side, link=link.strip()[:500], cadence=cadence,
                             position=(last.position + 1) if last else 0, client_id=client_id, room=ROOM, track="creative")
    session.add(channel)
    session.commit()
    session.refresh(channel)
    return channel


def edit_channel(session: Session, channel: ContentChannel, changes: dict) -> ContentChannel:
    """Rename, change, pause, bring back or remove (hide) a channel. The same change twice is harmless."""
    _check_channel(changes)
    for key in ("name", "kind", "side", "link", "cadence", "status"):
        if key in changes and changes[key] is not None:
            value = changes[key].strip() if isinstance(changes[key], str) and key in ("name", "link") else changes[key]
            setattr(channel, key, value[:80] if key == "name" else value[:500] if key == "link" else value)
    channel.updated_at = _now()
    session.add(channel)
    session.commit()
    session.refresh(channel)
    return channel


def reorder(session: Session, ids: list[int]) -> None:
    """Put the channels in the phone's order. Channels it didn't mention keep their place after those it did."""
    rows = {row.id: row for row in channels(session, include_removed=True)}
    order = [rows[item] for item in ids if item in rows] + [row for row in rows.values() if row.id not in set(ids)]
    for position, row in enumerate(order):
        if row.position != position:
            row.position, row.updated_at = position, _now()
            session.add(row)
    session.commit()


def _week_start(today: date) -> date:
    return today - timedelta(days=today.weekday())  # Monday


def channel_json(row: ContentChannel, posts: list[ContentPost], today: date) -> dict:
    mine = [post for post in posts if post.channel_id == row.id]
    week = _week_start(today)
    posted_week = sum(1 for post in mine if post.status == "posted" and post.posted_on and post.posted_on >= week)
    planned_week = sum(1 for post in mine if post.status not in ("posted", "dismissed") and post.planned_on
                       and week <= post.planned_on < week + timedelta(days=7))
    return {"id": row.id, "name": row.name, "kind": row.kind, "side": row.side, "link": row.link, "cadence": row.cadence,
            "cadence_label": CADENCES.get(row.cadence, ""), "status": row.status, "position": row.position,
            "posted_this_week": posted_week, "planned_this_week": planned_week, "per_week": PER_WEEK.get(row.cadence),
            "last_posted_on": max((post.posted_on for post in mine if post.posted_on), default=None)}


# ---------------------------------------------------------------- ideas and posts

def _origin_title(session: Session, origin: str) -> str:
    kind, _, raw = origin.partition(":")
    try:
        item = int(raw)
    except ValueError:
        return ""
    if kind == "project":
        row = session.get(Project, item)
        return row.title if row else ""
    if kind == "mission":
        row = session.get(ProjectTask, item)
        return row.title if row else ""
    return ""


def add_idea(session: Session, title: str, notes: str = "", side: str = "personal", origin: str = "typed", client_id: str = "",
             source: str = "phone") -> ContentPost:
    """Flag something as post-worthy. Resending the same phone id, or flagging the same project or mission twice
    while the first is still waiting, keeps the one already there."""
    if client_id:
        existing = session.exec(select(ContentPost).where(ContentPost.client_id == client_id)).first()
        if existing:
            return existing
    if origin and origin != "typed" and not origin.startswith("crew:"):
        existing = session.exec(select(ContentPost).where(ContentPost.origin == origin, ContentPost.status.in_(WAITING))).first()
        if existing:
            return existing
    title = (title or "").strip() or _origin_title(session, origin)
    if not title:
        raise ValueError("Say what the idea is.")
    if side not in SIDES:
        raise ValueError("Choose personal or business.")
    post = ContentPost(title=title[:200], notes=(notes or "").strip()[:4000], side=side, origin=origin or "typed",
                       client_id=client_id, room=ROOM, track="creative", source=source)
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def plan(session: Session, post: ContentPost, channel_ids: list[int], planned_on: date | None = None) -> list[ContentPost]:
    """Plan an idea for one or more channels. The idea takes the first channel; each other channel gets its own post in
    the same group. Channels already in the group are skipped, so resending is harmless."""
    wanted = [session.get(ContentChannel, item) for item in dict.fromkeys(channel_ids)]
    wanted = [row for row in wanted if row is not None and row.status != "removed"]
    if not wanted:
        raise ValueError("Choose at least one channel.")
    group = post.group_id or post.id
    family = list(session.exec(select(ContentPost).where((ContentPost.group_id == group) | (ContentPost.id == group))).all())
    taken = {row.channel_id for row in family if row.channel_id}
    now = _now()
    if post.channel_id is None:
        first = wanted.pop(0)
        post.channel_id, post.side = first.id, first.side
        if planned_on and not post.planned_on:
            post.planned_on = planned_on
        post.updated_at = now
        session.add(post)
        taken.add(first.id)
    if any(row.id not in taken for row in wanted):
        post.group_id = group
        session.add(post)
    for channel in wanted:
        if channel.id in taken:
            continue
        session.add(ContentPost(title=post.title, notes=post.notes, side=channel.side, channel_id=channel.id, group_id=group,
                                planned_on=planned_on or post.planned_on, origin=post.origin, room=ROOM, track="creative",
                                source=post.source))
        taken.add(channel.id)
    session.commit()
    return list(session.exec(select(ContentPost).where((ContentPost.group_id == group) | (ContentPost.id == group))
                             .order_by(ContentPost.id)).all())


def edit_post(session: Session, post: ContentPost, changes: dict, today: date) -> ContentPost:
    """Marcus's edits. Ticking "posted" stamps today unless he gave a date. The same change twice is harmless."""
    if "status" in changes and changes["status"] not in STATUSES:
        raise ValueError("Choose idea, drafting, ready, posted or dismissed.")
    if "side" in changes and changes["side"] not in SIDES:
        raise ValueError("Choose personal or business.")
    if "channel_id" in changes and changes["channel_id"] is not None:
        channel = session.get(ContentChannel, changes["channel_id"])
        if channel is None or channel.status == "removed":
            raise ValueError("That channel isn't there any more.")
    if "title" in changes and not str(changes["title"] or "").strip():
        raise ValueError("A post needs a title.")
    limits = {"title": 200, "notes": 4000, "caption": 8000, "post_url": 500}
    for key, value in changes.items():
        if key in limits and value is not None:
            setattr(post, key, str(value).strip()[:limits[key]] if key != "caption" else str(value)[:limits[key]])
        elif key in ("status", "side") and value is not None:
            setattr(post, key, value)
        elif key in ("channel_id", "planned_on", "posted_on"):
            setattr(post, key, value)
    if post.status == "posted" and post.posted_on is None:
        post.posted_on = today
    if post.status != "posted" and "status" in changes:
        post.posted_on = None
    post.updated_at = _now()
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def post_json(post: ContentPost, names: dict[int, ContentChannel], siblings: dict[int, list[int]]) -> dict:
    channel = names.get(post.channel_id) if post.channel_id else None
    group = post.group_id or post.id
    return {"id": post.id, "title": post.title, "notes": post.notes, "caption": post.caption, "status": post.status,
            "side": post.side, "channel_id": post.channel_id, "channel": channel.name if channel else None,
            "channel_kind": channel.kind if channel else None, "group_id": post.group_id,
            "also_on": [name for item in siblings.get(group, []) if item != post.channel_id and (name := getattr(names.get(item), "name", None))],
            "planned_on": post.planned_on.isoformat() if post.planned_on else None,
            "posted_on": post.posted_on.isoformat() if post.posted_on else None, "post_url": post.post_url, "origin": post.origin,
            "created_at": _iso(post.created_at)}


# ---------------------------------------------------------------- excursions

def is_excursion(item: Opportunity) -> bool:
    return bool(VISIBILITY.search(f"{item.opportunity_type} {item.category}"))


def excursions(session: Session, today: date) -> list[dict]:
    """Chances to be seen, from the Shuttle's open pipeline: why go, who to talk to, what to talk about."""
    rows = [item for item in session.exec(select(Opportunity).where(Opportunity.pipeline_stage.not_in(shuttle.CLOSED_SERVER))).all()
            if is_excursion(item)]
    projects = {row.id: row.title for row in session.exec(select(Project)).all()}
    out = []
    for item in rows:
        when = item.event_date or (item.event_start_at.date() if item.event_start_at else None) or item.deadline
        if when and when < today:
            continue
        contact = session.get(Contact, item.contact_id) if item.contact_id else None
        reason = (item.fit_rationale or item.recommended_next_action or item.description or "").strip()
        reason = re.split(r"(?<=[.!?])\s", reason, maxsplit=1)[0][:200]
        try:
            matched = [projects[int(value)] for value in json.loads(item.matched_projects or "[]") if int(value) in projects]
        except (TypeError, ValueError):
            matched = []
        topic = projects.get(item.project_id) if item.project_id else (matched[0] if matched else "")
        who = f"{contact.name}" + (f", {contact.organisation}" if contact and contact.organisation else "") if contact else item.organisation
        out.append({"id": item.id, "title": item.title, "kind": item.opportunity_type.replace("_", " "), "date": when.isoformat() if when else None,
                    "reason": reason or "A chance to be seen.", "who": who or "", "topic": topic or "",
                    "stage": shuttle.STAGES[shuttle.phone_stage(item)][0]})
    out.sort(key=lambda row: (row["date"] is None, row["date"] or "", row["title"]))
    return out[:8]


# ---------------------------------------------------------------- content days

def _waiting(session: Session) -> list[ContentPost]:
    return list(session.exec(select(ContentPost).where(ContentPost.status.in_(WAITING))).all())


def _creative_day(session: Session, day: date, zone) -> bool:
    info = day_context.Day(session, day, zone)
    return not info.working and info.key not in NOT_CREATIVE_DAYS


def offer_content_day(session: Session, today: date, now: datetime | None = None) -> ProposedBlock | None:
    """On a free creative day with ideas waiting, offer one content session as a ghost block. At most one a week;
    Marcus approves, moves or skips it in Navigation. Never notifies on its own."""
    now = now or _now()
    if len(_waiting(session)) < CONTENT_DAY_MIN_IDEAS:
        return None
    zone = day_context.zone_for(session)
    since = datetime.combine(today - timedelta(days=6), time.min, zone).astimezone(timezone.utc)
    recent = session.exec(select(ProposedBlock).where(ProposedBlock.tags == CONTENT_DAY_TAG, ProposedBlock.start_at >= since)).first()
    if recent is not None:
        return None
    availability = schedule.Availability(session, now, today + timedelta(days=CONTENT_DAY_LOOKAHEAD))
    for offset in range(CONTENT_DAY_LOOKAHEAD):
        day = today + timedelta(days=offset)
        if not _creative_day(session, day, zone):
            continue
        for start, end in availability.free_windows(day):
            if end - start >= timedelta(minutes=CONTENT_DAY_MINUTES):
                ideas = len(_waiting(session))
                block = ProposedBlock(title="Content session", start_at=start.astimezone(timezone.utc),
                                      end_at=(start + timedelta(minutes=CONTENT_DAY_MINUTES)).astimezone(timezone.utc),
                                      reason=f"{ideas} ideas waiting in Comms. Make a batch in one go instead of posting every day.",
                                      created_by=(member.name if (member := clara(session)) else "Comms"), room=ROOM, track="creative",
                                      tags=CONTENT_DAY_TAG, source="rule:content_day")
                session.add(block)
                session.commit()
                session.refresh(block)
                return block
    return None


def content_day(session: Session, now: datetime | None = None) -> dict | None:
    now = now or _now()
    block = session.exec(select(ProposedBlock).where(ProposedBlock.tags == CONTENT_DAY_TAG, ProposedBlock.status == "proposed",
                                                     ProposedBlock.end_at > now).order_by(ProposedBlock.start_at)).first()
    if block is None:
        return None
    return {"id": block.id, "title": block.title, "start_at": _iso(block.start_at), "end_at": _iso(block.end_at), "reason": block.reason}


# ---------------------------------------------------------------- the screen

def screen(session: Session, now: datetime | None = None) -> dict:
    """Everything the Comms room shows, in one request."""
    now = now or _now()
    today = crew_life.local_today(session)
    every = channels(session, include_removed=True)
    names = {row.id: row for row in every}
    posts = list(session.exec(select(ContentPost).where(ContentPost.status != "dismissed")).all())
    siblings: dict[int, list[int]] = {}
    for post in posts:
        if post.channel_id:
            siblings.setdefault(post.group_id or post.id, []).append(post.channel_id)
    cutoff = today - timedelta(days=RECENT_POSTED_DAYS)
    ideas = sorted([post for post in posts if post.channel_id is None and post.status in WAITING],
                   key=lambda post: _iso(post.created_at) or "", reverse=True)
    calendar = [post for post in posts if post.channel_id is not None
                and (post.status != "posted" or (post.posted_on or today) >= cutoff)]
    calendar.sort(key=lambda post: (post.status == "posted", post.planned_on is None, post.planned_on or date.max, post.id or 0))
    member = clara(session)
    return {
        "today": today.isoformat(),
        "officer": {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color} if member else None,
        "channels": [channel_json(row, posts, today) for row in every if row.status != "removed"],
        "removed": [{"id": row.id, "name": row.name} for row in every if row.status == "removed"],
        "ideas": [post_json(post, names, siblings) for post in ideas],
        "calendar": [post_json(post, names, siblings) for post in calendar],
        "excursions": excursions(session, today),
        "content_day": content_day(session, now),
        "kinds": KINDS, "sides": SIDES, "cadences": CADENCES,
    }


def glance(session: Session, today: date) -> dict:
    """The carousel's line for Comms."""
    ideas = session.exec(select(ContentPost.id).where(ContentPost.status.in_(WAITING), ContentPost.channel_id.is_(None))).all()
    upcoming = list(session.exec(select(ContentPost).where(ContentPost.channel_id.is_not(None), ContentPost.status.in_(("idea", "drafting", "ready")),
                                                           ContentPost.planned_on >= today).order_by(ContentPost.planned_on).limit(3)).all())
    names = {row.id: row.name for row in channels(session, include_removed=True)}
    highlights = [{"label": ("Today" if post.planned_on == today else post.planned_on.strftime("%a %-d %b")) + f" · {names.get(post.channel_id, '')}",
                   "value": post.title, "symbol": "megaphone.fill", "progress": None, "cents": None} for post in upcoming]
    line = f"Next: {upcoming[0].title}" if upcoming else (f"{len(ideas)} idea{'s' if len(ideas) != 1 else ''} waiting" if ideas else "Nothing planned")
    return {"line": line, "detail": f"{len(ideas)} idea{'s' if len(ideas) != 1 else ''} waiting" if ideas and upcoming else "",
            "badge": 0, "highlights": highlights}


# ---------------------------------------------------------------- Clara

async def write_caption(session: Session, post: ContentPost) -> str:
    """A caption draft in Marcus's voice, for him to edit. Never posted by the app."""
    member = clara(session) or session.exec(select(CrewMember).where(CrewMember.active.is_(True)).order_by(CrewMember.id)).first()
    if member is None:
        raise ValueError("Add an active crew member before asking for a caption.")
    profile = session.get(UserProfile, 1) or UserProfile()
    channel = session.get(ContentChannel, post.channel_id) if post.channel_id else None
    where = f"{channel.name} ({KINDS.get(channel.kind, channel.kind).lower()})" if channel else "social media"
    side = "Flammington Studios, Marcus's studio (write as the studio)" if post.side == "business" else "Marcus personally (write as Marcus, first person)"
    completion = await ai.complete(member, [
        {"role": "system", "content": "Write one caption draft for Marcus to edit and post himself. It is a draft only; never say it was posted. "
                                      "Use only the facts given; never invent results, numbers, people or dates. Match the platform: short and "
                                      "punchy with a few relevant hashtags for social, a title-and-summary for video, an opening paragraph for a blog. "
                                      "Return only the caption text.\n\n"
                                      f"Voice: {profile.tone_preferences}\nWho Marcus is: {profile.bio[:800]}"},
        {"role": "user", "content": f"Channel: {where}\nPosting as: {side}\nPost: {post.title}\nNotes: {post.notes or 'none'}\n"
                                    f"Current draft (improve it if there is one): {post.caption or 'none'}"},
    ], tool_schemas=[])
    text = completion.text.strip()
    if not text:
        raise ValueError("The crew didn't return a caption. Try again.")
    return text[:8000]


def chat_context(session: Session, today: date) -> str:
    """What Clara knows about Comms in a chat: channels, waiting ideas and what's planned."""
    rows = channels(session)
    lines = ["Comms channels: " + ("; ".join(f"{row.name} ({KINDS.get(row.kind, row.kind).lower()}, {SIDES[row.side].lower()}, "
                                              f"{CADENCES.get(row.cadence, 'no target').lower()}{', paused' if row.status == 'paused' else ''})"
                                              for row in rows) or "none yet")]
    ideas = [post.title for post in session.exec(select(ContentPost).where(ContentPost.channel_id.is_(None), ContentPost.status.in_(WAITING))
                                                 .order_by(ContentPost.id.desc()).limit(8)).all()]
    lines.append("Ideas waiting: " + ("; ".join(ideas) or "none"))
    names = {row.id: row.name for row in channels(session, include_removed=True)}
    planned = session.exec(select(ContentPost).where(ContentPost.channel_id.is_not(None), ContentPost.status.in_(("idea", "drafting", "ready")))
                           .order_by(ContentPost.planned_on.is_(None), ContentPost.planned_on).limit(8)).all()
    lines.append("Planned posts: " + ("; ".join(f"{post.title} on {names.get(post.channel_id, '?')}"
                                                + (f" {post.planned_on:%a %-d %b}" if post.planned_on else "") + f" ({post.status})"
                                                for post in planned) or "none"))
    lines.append("To suggest a new content idea, use suggest_content_idea; Marcus accepts or declines it. Never say anything was posted.")
    return "\n".join(lines)
