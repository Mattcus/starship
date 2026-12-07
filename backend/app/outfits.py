"""The outfit engine (Phase 3, slice D). Plain rules, no AI: daily use never waits on a model.

Inputs: the forecast (how cold it feels while Marcus is out, and rain), the day type, the dressiest event of the day,
the season, what's available (tagged, accepted, not in the wash, lent or in repair), recent wears, favourites and
comfort. Output: a pick and two alternatives, each with a one-line reason and any warnings. Saved outfits that fit the day
come first (slice E). The customiser swaps single pieces and asks `check` for the reason and warnings.

The weights and preferences are style rules (plain data, `stylerule`). Marcus can change them; the Stylist can only
propose a change, which waits for his approval (see `suggest_style_rule`).
"""
from __future__ import annotations

import itertools
import json
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import day_context, schedule, wardrobe, weather
from .models import CalendarRole, EventRule, Outfit, Room, StyleRule, SuggestionFeedback, WardrobeItem, WearLog

# ---------------------------------------------------------------- the rules (plain data)

DRESS_LEVELS = {"casual": "Casual", "smart_casual": "Smart casual", "smart": "Smart", "formal": "Formal"}
DRESS_FORMALITY = {"casual": 2, "smart_casual": 3, "smart": 4, "formal": 5}

# key: (default, label, description, kind, choices or (min, max))
RULES: dict[str, tuple] = {
    "office_formality": (3, "Office days", "How dressy an office day is (1 lounge … 5 formal).", "scale", (1, 5)),
    "home_formality": (2, "Other days", "How dressy a day at home or off is.", "scale", (1, 5)),
    "outer_below": (15, "Layer up below", "Add an outer layer when it feels colder than this while you're out (°C).", "number", (0, 30)),
    "rain_outer_from": (40, "Rain layer from", "Add a rain-friendly layer when the chance of rain while you're out is at least this (%).", "number", (0, 100)),
    "repeat_days": (3, "Rest worn pieces", "Rank a piece lower if you wore it in the last this many days.", "number", (0, 14)),
    "comfort_first": (False, "Comfort first", "Always lean towards the comfiest pieces.", "toggle", None),
    "colour_mood": ("any", "Colours", "Which colours to lean towards.", "choice", ("any", "dark", "light", "bright")),
    "favourite_boost": (1, "Favourites", "How much to favour pieces marked as favourites (0 none … 3 a lot).", "number", (0, 3)),
}
COLOUR_MOODS = {"any": "Any", "dark": "Darker", "light": "Lighter", "bright": "Brighter"}

DARK = {"black", "navy", "grey", "olive", "brown", "burgundy", "denim"}
LIGHT = {"white", "cream", "beige", "tan", "grey"}
BRIGHT = {"red", "yellow", "orange", "pink", "purple", "green", "blue", "pattern"}
NEUTRAL = {"black", "white", "grey", "navy", "denim", "beige", "cream", "tan"}
# A small, fixed table of pairs that fight. Neutrals go with anything.
CLASHES = {frozenset(pair) for pair in (("pattern", "pattern"), ("red", "pink"), ("red", "orange"), ("red", "burgundy"),
                                        ("orange", "pink"), ("orange", "purple"), ("green", "red"), ("brown", "black"),
                                        ("yellow", "purple"), ("purple", "red"), ("blue", "green"))}

DAY_BASE = {"office": "office_formality", "wfh": "home_formality", "show": "home_formality", "day_off": "home_formality",
            "family": "home_formality", "deep_work": "home_formality", "low_energy": "home_formality", "sick": "home_formality"}
COMFORT_DAYS = {"sick", "low_energy"}
SLOTS = ("outer", "top", "bottom", "one_piece", "shoes")
SLOT_LABELS = {"outer": "Outer layer", "top": "Top", "bottom": "Bottom", "one_piece": "One-piece", "shoes": "Shoes"}


def rules(session: Session) -> dict:
    """Every rule's value: Marcus's (or an approved proposal's) where set, else the default."""
    saved = {row.key: row for row in session.exec(select(StyleRule)).all()}
    values = {}
    for key, (default, *_rest) in RULES.items():
        try:
            values[key] = json.loads(saved[key].value) if key in saved else default
        except ValueError:
            values[key] = default
    return values


def check_rule(key: str, value):
    """The value, cleaned, or ValueError. Used for Marcus's edits and the Stylist's proposals alike."""
    if key not in RULES:
        raise ValueError("Unknown style rule.")
    default, label, _, kind, limits = RULES[key]
    if kind == "toggle":
        if not isinstance(value, bool):
            raise ValueError(f"{label} is on or off.")
        return value
    if kind == "choice":
        if value not in limits:
            raise ValueError(f"{label} is one of {', '.join(limits)}.")
        return value
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} needs a number.") from exc
    if not limits[0] <= number <= limits[1]:
        raise ValueError(f"{label} goes from {limits[0]} to {limits[1]}.")
    return number


def set_rule(session: Session, key: str, value, set_by: str = "marcus", why: str = "") -> StyleRule:
    value = check_rule(key, value)
    row = session.exec(select(StyleRule).where(StyleRule.key == key)).first() or StyleRule(key=key)
    row.value, row.set_by, row.why, row.updated_at = json.dumps(value), set_by[:80], why.strip()[:300], datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    return row


def rules_json(session: Session) -> list[dict]:
    values = rules(session)
    saved = {row.key: row for row in session.exec(select(StyleRule)).all()}
    out = []
    for key, (default, label, description, kind, limits) in RULES.items():
        row = saved.get(key)
        out.append({"key": key, "label": label, "description": description, "kind": kind, "value": values[key],
                    "default": default, "min": limits[0] if kind in ("scale", "number") else None,
                    "max": limits[1] if kind in ("scale", "number") else None,
                    "choices": [{"key": c, "label": COLOUR_MOODS.get(c, c)} for c in limits] if kind == "choice" else [],
                    "set_by": row.set_by if row else "", "why": row.why if row else ""})
    return out


# ---------------------------------------------------------------- dress levels

def set_dress_level(session: Session, *, title: str = "", calendar_name: str = "", level: str = "") -> None:
    """Tag events with this title (or every event in a calendar) casual, smart casual, smart or formal. "" clears it."""
    if level and level not in DRESS_LEVELS:
        raise ValueError("Unknown dress level.")
    if title.strip():
        key = schedule.rule_key(title)
        if not key:
            raise ValueError("That event needs a title.")
        row = session.exec(select(EventRule).where(EventRule.title_key == key)).first() or EventRule(title_key=key, title=title.strip()[:200])
        row.dress_level = level
        session.add(row)
    elif calendar_name.strip():
        row = session.get(CalendarRole, calendar_name) or CalendarRole(calendar_name=calendar_name, role=schedule.Classifier(session).role_of(calendar_name))
        row.dress_level = level
        session.add(row)
    else:
        raise ValueError("Say which event or calendar.")
    session.commit()


def dress_for(session: Session, event) -> str:
    rule = session.exec(select(EventRule).where(EventRule.title_key == schedule.rule_key(event.title or ""))).first()
    if rule and rule.dress_level:
        return rule.dress_level
    role = session.get(CalendarRole, event.calendar_name) if event.calendar_name else None
    return role.dress_level if role and role.dress_level else ""


# ---------------------------------------------------------------- reading the day

def _target_warmth(feels: int | None, season: str) -> int:
    """How warm the outfit as a whole should be, 1 … 5, from how cold it feels while out (or the season)."""
    if feels is None:
        return {"summer": 2, "autumn": 3, "winter": 4, "spring": 3}[season]
    if feels >= 24:
        return 1
    if feels >= 19:
        return 2
    if feels >= 14:
        return 3
    if feels >= 9:
        return 4
    return 5


class DayNeeds:
    """What the day asks of an outfit."""

    def __init__(self, session: Session, day: date, values: dict, forecast_day: dict | None, season: str):
        zone = day_context.zone_for(session)
        info = day_context.Day(session, day, zone)
        self.day, self.day_type, self.season = day, info.key, season
        self.forecast = forecast_day
        self.coldest = forecast_day.get("coldest_out") if forecast_day else None
        self.warmest = forecast_day.get("warmest_out") if forecast_day else None
        self.rain = forecast_day.get("rain_out", 0) if forecast_day else 0
        self.warmth = _target_warmth(self.coldest, season)
        self.need_outer = (self.coldest is not None and self.coldest < values["outer_below"]) or self.rain >= values["rain_outer_from"] \
            or (self.coldest is None and season == "winter")
        self.need_rain = self.rain >= values["rain_outer_from"]
        base = values[DAY_BASE.get(self.day_type, "home_formality")]
        self.event, self.event_level = None, ""
        for event in info.events:
            level = dress_for(session, event)
            if level and DRESS_FORMALITY[level] > DRESS_FORMALITY.get(self.event_level, 0):
                self.event, self.event_level = event, level
        self.formality = max(base, DRESS_FORMALITY[self.event_level]) if self.event_level else base
        self.comfort_first = values["comfort_first"] or self.day_type in COMFORT_DAYS


# ---------------------------------------------------------------- scoring

def _main_colour(item: WardrobeItem) -> str:
    colours = wardrobe._list(item.colours)
    return colours[0] if colours else ""


def _recent(session: Session, day: date, days: int) -> dict[int, int]:
    """Piece id → how many days ago it was last worn, within the window."""
    if days <= 0:
        return {}
    since = (day - timedelta(days=days)).isoformat()
    worn: dict[int, int] = {}
    latest: dict[str, WearLog] = {}
    for log in session.exec(select(WearLog).where(WearLog.worn_on >= since, WearLog.worn_on < day.isoformat()).order_by(WearLog.id)).all():
        latest[log.worn_on] = log  # if he changed his mind, the last one that day is what he wore
    for log in latest.values():
        ago = (day - date.fromisoformat(log.worn_on)).days
        for item_id in json.loads(log.item_ids or "[]"):
            worn[item_id] = min(ago, worn.get(item_id, ago))
    return worn


def _item_score(item: WardrobeItem, slot: str, needs: DayNeeds, values: dict, recent: dict[int, int]) -> float:
    score = 0.0
    if slot == "outer":
        target = needs.warmth
    elif slot == "top" and needs.need_outer:
        target = max(1, needs.warmth - 1)
    elif slot in ("bottom", "shoes"):
        target = max(1, needs.warmth - 1)
    else:
        target = needs.warmth
    score -= abs((item.warmth or 3) - target) * 1.2
    formality_weight = 0.8 if needs.comfort_first else 1.5
    score -= abs((item.formality or 2) - needs.formality) * formality_weight
    comfort = (item.comfort or 3) - 3
    score += comfort * (1.2 if needs.comfort_first else 0.4)
    seasons = wardrobe._list(item.seasons)
    if seasons and needs.season not in seasons:
        score -= 2
    if item.favourite:
        score += float(values["favourite_boost"])
    if item.id in recent:
        score -= 3.0 / max(1, recent[item.id])  # yesterday counts most
    if needs.need_rain and item.rain_ok:
        score += {"outer": 3, "shoes": 2}.get(slot, 0)  # past the rain threshold, a rain layer matters most
    if slot == "bottom" and item.category == "shorts" and (needs.warmest is None or needs.warmest < 22):
        score -= 3
    mood = values["colour_mood"]
    colour = _main_colour(item)
    if mood != "any" and colour in {"dark": DARK, "light": LIGHT, "bright": BRIGHT}[mood]:
        score += 0.6
    return score


def _clashes(items: list[WardrobeItem]) -> int:
    colours = [c for c in (_main_colour(item) for item in items) if c and c not in NEUTRAL]
    return sum(1 for a, b in itertools.combinations(colours, 2) if frozenset((a, b)) in CLASHES)


def _total(outfit: dict[str, WardrobeItem], needs: DayNeeds, values: dict, recent: dict[int, int]) -> float:
    """An outfit's score: its pieces, an outer layer when needed (and not when not), and colour clashes."""
    total = sum(_item_score(item, slot, needs, values, recent) for slot, item in outfit.items())
    if "outer" in outfit:
        total += 0 if needs.need_outer else -3
    elif needs.need_outer:
        total -= 4
    return round(total - 3 * _clashes(list(outfit.values())), 3)


def _arrange(items: list[WardrobeItem]) -> dict[str, WardrobeItem]:
    """Pieces → slots (the first piece for each slot wins; accessories aren't part of the outfit engine)."""
    outfit: dict[str, WardrobeItem] = {}
    for item in items:
        if item.layer in SLOTS and item.layer not in outfit:
            outfit[item.layer] = item
    return outfit


def _wearable(outfit: dict[str, WardrobeItem]) -> bool:
    return ("top" in outfit and "bottom" in outfit) or "one_piece" in outfit


# ---------------------------------------------------------------- building outfits

def _candidates(session: Session) -> dict[str, list[WardrobeItem]]:
    rows = session.exec(select(WardrobeItem).where(WardrobeItem.status == "available",
                                                   WardrobeItem.tag_state == "confirmed")).all()
    by_slot: dict[str, list[WardrobeItem]] = {slot: [] for slot in SLOTS}
    for item in rows:
        if item.layer in by_slot:
            by_slot[item.layer].append(item)
    return by_slot


def _reason(needs: DayNeeds, outfit: dict[str, WardrobeItem]) -> str:
    parts = []
    if needs.day_type in COMFORT_DAYS:
        parts.append(f"{day_context.DAY_TYPES[needs.day_type]}: comfiest first")
    if needs.event_level and needs.event is not None:
        parts.append(f"{needs.event.title}: {DRESS_LEVELS[needs.event_level].lower()}")
    if needs.forecast:
        start = f"{needs.coldest}° start" if needs.coldest is not None else needs.forecast.get("label", "")
        rain = f", {needs.rain}% rain" if needs.rain >= 20 else ""
        if "outer" in outfit:
            parts.append(f"{start}{rain}: {outfit['outer'].name.lower() or 'a layer'} on")
        elif needs.warmest is not None and needs.warmest >= 24:
            parts.append(f"Warm out, up to {needs.warmest}°: keep it light")
        else:
            parts.append(f"{start}{rain}")
    elif not parts:
        parts.append(f"No forecast yet: dressed for {needs.season}")
    return " · ".join(parts)


def _warnings(needs: DayNeeds, outfit: dict[str, WardrobeItem]) -> list[str]:
    warnings = []
    layer = outfit.get("outer")
    body = outfit.get("top") or outfit.get("one_piece")
    warmth = max((body.warmth or 3) if body else 0, ((layer.warmth or 3) + 1) if layer else 0)
    if needs.coldest is not None and warmth < needs.warmth - 1:
        warnings.append(f"Light for {needs.coldest}° while you're out")
    if needs.warmest is not None and needs.warmest >= 26 and warmth >= 4:
        warnings.append(f"Warm for {needs.warmest}° later")
    if needs.need_rain and not any(piece.rain_ok for piece in outfit.values()):
        warnings.append(f"Nothing for the rain ({needs.rain}%)")
    if needs.need_outer and not layer:
        warnings.append("Could use an outer layer")
    dressiness = [piece.formality or 2 for slot, piece in outfit.items() if slot in ("top", "bottom", "one_piece")]
    if needs.event_level and dressiness and min(dressiness) < needs.formality - 1:
        warnings.append(f"Casual for {needs.event.title}")
    if "shoes" not in outfit:
        warnings.append("No shoes tagged yet")
    return warnings


def _piece_json(slot: str, item: WardrobeItem) -> dict:
    return {"slot": slot, "slot_label": SLOT_LABELS[slot], "item": wardrobe.item_json(item)}


def build(session: Session, day: date, forecast_day: dict | None, season: str, *, keep: dict[str, int] | None = None) -> dict:
    """The pick and two alternatives for a day. `keep` pins slots to pieces (the customiser in slice E)."""
    values = rules(session)
    needs = DayNeeds(session, day, values, forecast_day, season)
    recent = _recent(session, day, int(values["repeat_days"]))
    pool = _candidates(session)
    keep = keep or {}
    options: dict[str, list[int]] = {}
    ranked: dict[str, list[tuple[float, WardrobeItem]]] = {}
    for slot, items in pool.items():
        scored = sorted(((_item_score(item, slot, needs, values, recent), item) for item in items), key=lambda pair: (-pair[0], pair[1].id))
        options[slot] = [item.id for _, item in scored]
        if slot in keep:
            scored = [pair for pair in scored if pair[1].id == keep[slot]] or scored[:0]
        ranked[slot] = scored[:6]

    shapes = []
    if ranked["top"] and ranked["bottom"]:
        shapes.append(("top", "bottom"))
    if ranked["one_piece"]:
        shapes.append(("one_piece",))
    combos = []
    for shape in shapes:
        slots = list(shape) + (["shoes"] if ranked["shoes"] else [])
        outer_options = [None] + ([pair for pair in ranked["outer"]] if ranked["outer"] else [])
        for chosen in itertools.product(*(ranked[slot] for slot in slots)):
            for outer in outer_options:
                outfit = dict(zip(slots, (item for _, item in chosen)))
                if outer is not None:
                    outfit["outer"] = outer[1]
                if "outer" in keep and "outer" not in outfit:
                    continue
                combos.append((_total(outfit, needs, values, recent), outfit))
    combos.sort(key=lambda pair: (-pair[0], sorted(item.id for item in pair[1].values())))

    # Saved outfits come first when they fit the day: every piece ready, nothing to warn about, and close to the best.
    ready = {item.id: item for items in pool.values() for item in items}
    best = combos[0][0] if combos else None
    fitting: list[tuple[float, dict, Outfit]] = []
    for row in ([] if keep else session.exec(select(Outfit).where(Outfit.archived.is_(False)).order_by(Outfit.id)).all()):
        ids = json.loads(row.item_ids or "[]")
        if not ids or any(item_id not in ready for item_id in ids):
            continue
        outfit = _arrange([ready[item_id] for item_id in ids])
        if not _wearable(outfit) or [w for w in _warnings(needs, outfit) if not w.startswith("No shoes")]:
            continue
        total = _total(outfit, needs, values, recent)
        if best is None or total >= best - SAVED_SLACK:
            fitting.append((total, outfit, row))
    fitting.sort(key=lambda entry: (-entry[0], entry[2].id))

    def core_of(outfit: dict) -> dict:
        return {slot: item.id for slot, item in outfit.items() if slot in ("top", "bottom", "one_piece")}

    picked: list[tuple[float, dict, Outfit | None]] = []
    for total, outfit, row in [*fitting, *((total, outfit, None) for total, outfit in combos)]:
        if any(core_of(outfit) == core_of(other) for _, other, _ in picked):
            continue  # alternatives change the main pieces, not just the shoes
        picked.append((total, outfit, row))
        if len(picked) == 3:
            break

    def outfit_json(index: int, total: float, outfit: dict, row: Outfit | None = None) -> dict:
        reason = _reason(needs, outfit)
        if row is not None:
            reason = f"Your saved “{row.name}” · {reason}"
        if index:
            main = picked[0][1]
            dressier = sum(p.formality or 2 for p in outfit.values()) - sum(p.formality or 2 for p in main.values())
            comfier = sum(p.comfort or 3 for p in outfit.values()) - sum(p.comfort or 3 for p in main.values())
            reason = ("A bit dressier" if dressier > 0 else "More relaxed" if dressier < 0 else "Comfier" if comfier > 0 else "Another way") + " · " + reason
        return {"pieces": [_piece_json(slot, outfit[slot]) for slot in SLOTS if slot in outfit],
                "item_ids": [outfit[slot].id for slot in SLOTS if slot in outfit],
                "reason": reason, "warnings": _warnings(needs, outfit), "score": total,
                "saved": {"id": row.id, "name": row.name} if row is not None else None}

    main = outfit_json(0, *picked[0]) if picked else None
    worn_today = worn(session, day)
    missing = [label for slot, label in (("top", "a top"), ("bottom", "a bottom"), ("shoes", "shoes"))
               if not pool[slot] and not (slot != "shoes" and pool["one_piece"])]
    return {
        "date": day.isoformat(), "day_type": needs.day_type, "day_label": day_context.DAY_TYPES.get(needs.day_type, needs.day_type),
        "dress": {"level": needs.event_level, "label": DRESS_LEVELS.get(needs.event_level, ""), "event": needs.event.title if needs.event else "",
                  "formality": needs.formality},
        "warmth": needs.warmth, "need_outer": needs.need_outer,
        "pick": main,
        "alternatives": [outfit_json(i, *entry) for i, entry in enumerate(picked[1:], start=1)],
        "missing": missing,
        "options": [{"slot": slot, "slot_label": SLOT_LABELS[slot], "item_ids": options[slot]} for slot in SLOTS if options.get(slot)],
        "worn": worn_today,
        "wearing": _wearing(session, needs, worn_today, main),
    }


def _wearing(session: Session, needs: DayNeeds, worn_today: dict | None, main: dict | None) -> dict | None:
    """What he said he's wearing, when it isn't the pick: the big mannequin shows this for the rest of the day.
    A new day has nothing logged yet, so each morning starts on the new pick."""
    if worn_today is None or (main is not None and set(main["item_ids"]) == set(worn_today["item_ids"])):
        return None
    rows = [session.get(WardrobeItem, item_id) for item_id in worn_today["item_ids"]]
    outfit = _arrange([row for row in rows if row is not None and row.status != "removed"])
    if not outfit:
        return None
    row = session.get(Outfit, worn_today["outfit_id"]) if worn_today.get("outfit_id") else None
    reason = _reason(needs, outfit)
    if row is not None:
        reason = f"Your saved “{row.name}” · {reason}"
    return {"pieces": [_piece_json(slot, outfit[slot]) for slot in SLOTS if slot in outfit],
            "item_ids": [outfit[slot].id for slot in SLOTS if slot in outfit],
            "reason": reason, "warnings": _warnings(needs, outfit), "score": _total(outfit, needs, rules(session), {}),
            "saved": {"id": row.id, "name": row.name} if row is not None else None}


def _inputs(session: Session, now: datetime | None = None, day: date | None = None) -> tuple[date, dict | None, str]:
    """Which day to dress for (today until 7pm, then tomorrow, matching the weather card), its forecast and its name."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(day_context.zone_for(session)).date()
    forecast = weather.forecast(session, now=now)
    if day is None:
        day = today + timedelta(days=1) if now.astimezone(day_context.zone_for(session)).hour >= 19 else today
    if day == today:
        return day, (forecast["today"] if not forecast["stale"] else None), "Today"
    if day == today + timedelta(days=1):
        return day, forecast["tomorrow"], "Tomorrow"
    return day, None, day.strftime("%A")


def for_screen(session: Session, now: datetime | None = None) -> dict:
    """Today's pick until 7pm, then tomorrow's, matching the weather card."""
    day, forecast_day, title = _inputs(session, now)
    result = build(session, day, forecast_day, weather.season_for(day))
    result["title"] = title
    result["weather_line"] = weather.line(forecast_day)
    return result


def check(session: Session, item_ids: list[int], day: date | None = None, now: datetime | None = None) -> dict:
    """The customiser's answer for pieces Marcus put together himself: the reason and any warnings, straight away."""
    day, forecast_day, _title = _inputs(session, now, day)
    values = rules(session)
    needs = DayNeeds(session, day, values, forecast_day, weather.season_for(day))
    rows = [session.get(WardrobeItem, item_id) for item_id in item_ids]
    outfit = _arrange([row for row in rows if row is not None and row.status != "removed"])
    warnings = _warnings(needs, outfit)
    if not _wearable(outfit):
        warnings.insert(0, "Needs a top and a bottom (or a one-piece)")
    return {"date": day.isoformat(), "item_ids": [outfit[slot].id for slot in SLOTS if slot in outfit],
            "reason": _reason(needs, outfit), "warnings": warnings}


# ---------------------------------------------------------------- wearing it, and saved outfits

SAVED_SLACK = 4.0  # a saved outfit is offered first if it scores within this of the best pick
WEAR_SOURCES = ("pick", "custom", "saved")


def _ids(session: Session, item_ids: list[int]) -> list[int]:
    """The pieces that exist and aren't removed, in order, once each."""
    seen, out = set(), []
    for item_id in item_ids:
        row = session.get(WardrobeItem, item_id)
        if row is not None and row.status != "removed" and item_id not in seen:
            seen.add(item_id)
            out.append(item_id)
    return out


def _wear_json(log: WearLog) -> dict:
    return {"id": log.id, "date": log.worn_on, "item_ids": json.loads(log.item_ids or "[]"), "outfit_id": log.outfit_id,
            "source": log.source, "client_id": log.client_id}


def worn(session: Session, day: date) -> dict | None:
    """What he said he's wearing that day (the last one, if he changed his mind)."""
    log = session.exec(select(WearLog).where(WearLog.worn_on == day.isoformat()).order_by(WearLog.id.desc())).first()
    return _wear_json(log) if log else None


def wear(session: Session, *, item_ids: list[int], day: date | None = None, source: str = "pick",
         outfit_id: int | None = None, client_id: str = "") -> dict:
    """"Wearing this": log it. Safe to resend (the phone's offline queue); a second outfit that day replaces the first."""
    if client_id:
        existing = session.exec(select(WearLog).where(WearLog.client_id == client_id)).first()
        if existing is not None:
            return _wear_json(existing)
    ids = _ids(session, item_ids)
    if not ids:
        raise ValueError("Pick at least one piece.")
    if source not in WEAR_SOURCES:
        raise ValueError("Unknown source.")
    day = day or datetime.now(timezone.utc).astimezone(day_context.zone_for(session)).date()
    log = WearLog(worn_on=day.isoformat(), item_ids=json.dumps(ids), source=source,
                  outfit_id=outfit_id if outfit_id and session.get(Outfit, outfit_id) else None, client_id=client_id[:80])
    session.add(log)
    session.commit()
    session.refresh(log)
    return _wear_json(log)


def saved_json(session: Session, row: Outfit) -> dict:
    items = [session.get(WardrobeItem, item_id) for item_id in json.loads(row.item_ids or "[]")]
    outfit = _arrange([item for item in items if item is not None and item.status != "removed"])
    return {"id": row.id, "client_id": row.client_id, "name": row.name, "item_ids": json.loads(row.item_ids or "[]"),
            "pieces": [_piece_json(slot, outfit[slot]) for slot in SLOTS if slot in outfit],
            "ready": all(item is not None and item.status == "available" for item in items)}


def saved(session: Session) -> list[dict]:
    return [saved_json(session, row) for row in session.exec(select(Outfit).where(Outfit.archived.is_(False)).order_by(Outfit.name, Outfit.id)).all()]


def save(session: Session, *, name: str, item_ids: list[int], client_id: str = "") -> Outfit:
    """Save and name an outfit he likes. Safe to resend."""
    if client_id:
        existing = session.exec(select(Outfit).where(Outfit.client_id == client_id)).first()
        if existing is not None:
            return existing
    name = name.strip()[:80]
    if not name:
        raise ValueError("Give the outfit a name.")
    ids = _ids(session, item_ids)
    if not _wearable(_arrange([session.get(WardrobeItem, item_id) for item_id in ids])):
        raise ValueError("An outfit needs a top and a bottom (or a one-piece).")
    row = Outfit(name=name, item_ids=json.dumps(ids), client_id=client_id[:80], room="wardrobe")
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def edit_saved(session: Session, outfit_id: int, *, name: str | None = None, archived: bool | None = None) -> Outfit:
    row = session.get(Outfit, outfit_id)
    if row is None:
        raise LookupError("Outfit not found")
    if name is not None and name.strip():
        row.name = name.strip()[:80]
    if archived is not None:
        row.archived = archived  # removing hides it; nothing is deleted
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------- on the Bridge

MORNING = (5, 11)  # the Bridge's morning segment, local hours [start, end)


def _room_on(session: Session) -> bool:
    room = session.get(Room, wardrobe.ROOM)
    return room is not None and room.state == "on"


def bridge_now(session: Session, now: datetime | None = None) -> dict | None:
    """In the morning, the Now card carries today's pick with "Wearing this" and "Change". Quiet otherwise."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(day_context.zone_for(session))
    if not (MORNING[0] <= local.hour < MORNING[1]) or not _room_on(session):
        return None
    day, forecast_day, _title = _inputs(session, now, local.date())
    result = build(session, day, forecast_day, weather.season_for(day))
    if not result["pick"]:
        return None
    return {"date": result["date"], "pick": result["pick"], "worn": result["worn"], "wearing": result["wearing"], "dress": result["dress"]}


def bridge_candidates(session: Session, today: date, now: datetime | None = None) -> list[dict]:
    """An event dressier than the day usually is brings a look for it, inside the Bridge's top three (its budget)."""
    now = now or datetime.now(timezone.utc)
    if not _room_on(session):
        return []
    day, forecast_day, _title = _inputs(session, now, today)
    values = rules(session)
    needs = DayNeeds(session, day, values, forecast_day, weather.season_for(day))
    base = values[DAY_BASE.get(needs.day_type, "home_formality")]
    event = needs.event
    if event is None or DRESS_FORMALITY[needs.event_level] <= base or schedule.aware(event.end_at) <= now:
        return []
    key = f"outfit-event-{day.isoformat()}-{schedule.rule_key(event.title or '')}"
    if worn(session, day) is not None or session.exec(select(SuggestionFeedback).where(SuggestionFeedback.key == key)).first():
        return []  # he's dressed, or he's seen it
    result = build(session, day, forecast_day, weather.season_for(day))
    if not result["pick"]:
        return []
    start = schedule.aware(event.start_at).astimezone(day_context.zone_for(session))
    when = "tonight" if start.hour >= 17 else f"at {start.strftime('%-I:%M %p').lower().replace(':00 ', ' ')}"
    names = ", ".join(piece["item"]["name"] for piece in result["pick"]["pieces"])
    return [{"key": key, "kind": "outfit", "track": "life",
             "base": 50.0, "title": f"{event.title} {when}: here's a look", "detail": f"{DRESS_LEVELS[needs.event_level]} · {names}",
             "room": wardrobe.ROOM, "bonus": 0.0}]


# ---------------------------------------------------------------- what the Stylist sees in chat

def chat_context(session: Session) -> str:
    values = rules(session)
    shown = wardrobe.items(session)
    ready = [item for item in shown if item.tag_state == "confirmed" and item.status == "available"]
    lines = [f"The closet: {len(shown)} pieces, {len(ready)} tagged and ready to wear."]
    try:
        pick = for_screen(session)
        if pick["pick"]:
            names = ", ".join(piece["item"]["name"] for piece in pick["pick"]["pieces"])
            lines.append(f"{pick['title']}'s pick: {names} ({pick['pick']['reason']}).")
        if pick["missing"]:
            lines.append("Missing for a full outfit: " + ", ".join(pick["missing"]) + ".")
    except Exception:
        pass
    try:
        from . import wardrobe_gaps
        lines += wardrobe_gaps.chat_lines(session)
    except Exception:
        pass
    lines.append("How outfits are picked (style rules; propose a change with suggest_style_rule, Marcus approves):")
    for key, (default, label, description, kind, limits) in RULES.items():
        lines.append(f"- {key} = {json.dumps(values[key])} ({label}: {description})")
    return "\n".join(lines)


def dress_screen(session: Session, now: datetime | None = None) -> dict:
    """Upcoming events (next two weeks, one row per title) and calendars, each with its dress level."""
    from .models import CalendarEvent
    now = now or datetime.now(timezone.utc)
    classifier = schedule.Classifier(session)
    rows = session.exec(select(CalendarEvent).where(CalendarEvent.end_at > now, CalendarEvent.start_at < now + timedelta(days=14))
                        .order_by(CalendarEvent.start_at)).all()
    seen, events = set(), []
    zone = day_context.zone_for(session)
    for event in rows:
        key = schedule.rule_key(event.title or "")
        if not key or key in seen or event.all_day or classifier.role(event) == "reminder":
            continue
        seen.add(key)
        rule = classifier.rules.get(key)
        role = session.get(CalendarRole, event.calendar_name) if event.calendar_name else None
        events.append({"title": event.title, "calendar": event.calendar_name, "next_at": schedule.aware(event.start_at).astimezone(zone).isoformat(),
                       "level": rule.dress_level if rule else "", "calendar_level": role.dress_level if role else ""})
    names = sorted({row.calendar_name for row in rows if row.calendar_name} | {row.calendar_name for row in session.exec(select(CalendarRole)).all()})
    calendars = [{"name": name, "role": classifier.role_of(name),
                  "level": (session.get(CalendarRole, name).dress_level if session.get(CalendarRole, name) else "")} for name in names]
    return {"events": events[:40], "calendars": calendars, "levels": DRESS_LEVELS}
