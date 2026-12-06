"""The Wardrobe (Phase 3): the closet catalogue. Plain rules; the Stylist's photo tagging is in wardrobe_tagging.

- An item is a piece of clothing with a photo and the tags the outfit engine will read (layer, category, colours,
  warmth, formality, rain, seasons, comfort). Marcus fills the tags in, or leaves them for the Stylist (slice B).
- Status: available, in the wash, lent, needing repair, or removed. Removing hides an item; it is never deleted.
- Photos are shrunk on the phone and stored as files in the media folder (outside git, copied by the backup job),
  each under a new random name, so a stored photo never changes.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session, select

from . import crew_seats
from .models import Room, WardrobeItem

ROOM = "wardrobe"
SEAT = "stylist"

LAYERS = {"top": "Tops", "bottom": "Bottoms", "one_piece": "One-pieces", "outer": "Outer layers", "shoes": "Shoes",
          "accessory": "Accessories"}
CATEGORIES: dict[str, dict[str, str]] = {
    "top": {"t_shirt": "T-shirt", "shirt": "Shirt", "polo": "Polo", "long_sleeve": "Long sleeve", "jumper": "Jumper",
            "hoodie": "Hoodie", "singlet": "Singlet", "other": "Other top"},
    "bottom": {"jeans": "Jeans", "trousers": "Trousers", "chinos": "Chinos", "shorts": "Shorts",
               "trackpants": "Trackpants", "other": "Other bottoms"},
    "one_piece": {"overalls": "Overalls", "jumpsuit": "Jumpsuit", "suit": "Suit", "other": "Other one-piece"},
    "outer": {"jacket": "Jacket", "coat": "Coat", "raincoat": "Raincoat", "blazer": "Blazer", "vest": "Vest",
              "other": "Other layer"},
    "shoes": {"sneakers": "Sneakers", "runners": "Runners", "boots": "Boots", "dress_shoes": "Dress shoes",
              "sandals": "Sandals", "other": "Other shoes"},
    "accessory": {"cap": "Cap", "hat": "Hat", "beanie": "Beanie", "scarf": "Scarf", "belt": "Belt", "watch": "Watch",
                  "bag": "Bag", "sunglasses": "Sunglasses", "other": "Other"},
}
# A fixed set, so the outfit engine's colour table (slice D) can read them.
COLOURS = {"black": "Black", "white": "White", "grey": "Grey", "navy": "Navy", "blue": "Blue", "denim": "Denim",
           "green": "Green", "olive": "Olive", "brown": "Brown", "tan": "Tan", "beige": "Beige", "cream": "Cream",
           "red": "Red", "burgundy": "Burgundy", "pink": "Pink", "purple": "Purple", "yellow": "Yellow",
           "orange": "Orange", "pattern": "Pattern"}
SEASONS = {"summer": "Summer", "autumn": "Autumn", "winter": "Winter", "spring": "Spring"}
STATUSES = {"available": "Ready to wear", "wash": "In the wash", "lent": "Lent out", "repair": "Needs repair",
            "removed": "Removed"}
TAG_STATES = ("needs_tags", "suggested", "confirmed")

# How a piece is drawn on Marcus's figure. Each kind has a usual look; a piece only stores what differs.
LOOK_OPTIONS: dict[str, dict[str, str]] = {
    "sleeves": {"none": "No sleeves", "short": "Short", "long": "Long"},
    "neck": {"crew": "Round", "v": "V-neck", "collar": "Collar", "hood": "Hood", "turtle": "High neck", "lapel": "Lapels"},
    "fit": {"slim": "Slim", "regular": "Regular", "loose": "Loose"},
    "length": {"short": "Short", "regular": "Regular", "long": "Long"},
    "pattern": {"plain": "Plain", "stripes": "Stripes", "check": "Check", "print": "Print"},
}
LOOK_KEYS = {"top": ["sleeves", "neck", "fit", "length", "pattern"], "bottom": ["fit", "length", "pattern"],
             "one_piece": ["sleeves", "neck", "fit", "length", "pattern"], "outer": ["sleeves", "neck", "fit", "length", "pattern"],
             "shoes": ["pattern"], "accessory": ["pattern"]}
_BASE_LOOK = {"sleeves": "long", "neck": "crew", "fit": "regular", "length": "regular", "pattern": "plain"}
_KIND_LOOK: dict[str, dict[str, dict[str, str]]] = {
    "top": {"t_shirt": {"sleeves": "short"}, "shirt": {"neck": "collar"}, "polo": {"sleeves": "short", "neck": "collar"},
            "hoodie": {"neck": "hood", "fit": "loose"}, "singlet": {"sleeves": "none"}, "other": {"sleeves": "short"}},
    "bottom": {"shorts": {"length": "short"}, "trackpants": {"fit": "loose"}},
    "one_piece": {"overalls": {"sleeves": "none"}, "jumpsuit": {"neck": "collar"}, "suit": {"neck": "lapel"}},
    "outer": {"jacket": {"neck": "collar"}, "coat": {"neck": "collar", "length": "long"}, "raincoat": {"neck": "hood"},
              "blazer": {"neck": "lapel", "fit": "slim"}, "vest": {"sleeves": "none", "neck": "v"},
              "other": {"neck": "collar"}},
}
SHADE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def look_defaults() -> dict[str, dict[str, dict[str, str]]]:
    """The usual look for every kind of piece, per layer, as the phone draws it."""
    return {layer: {kind: _BASE_LOOK | _KIND_LOOK.get(layer, {}).get(kind, {}) for kind in kinds}
            for layer, kinds in CATEGORIES.items()}


def clean_look(raw, layer: str, category: str) -> dict:
    """Keep only known keys and values, and only what differs from the kind's usual look. Never raises."""
    if not isinstance(raw, dict):
        return {}
    usual = _BASE_LOOK | _KIND_LOOK.get(layer, {}).get(category, {})
    out = {key: raw[key] for key, options in LOOK_OPTIONS.items() if raw.get(key) in options and raw[key] != usual[key]}
    shade = raw.get("shade")
    if isinstance(shade, str) and SHADE.match(shade):
        out["shade"] = shade.upper()
    return out


def own_look(item: WardrobeItem) -> dict:
    try:
        value = json.loads(item.look or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def full_look(item: WardrobeItem) -> dict:
    """What the figure draws: the kind's usual look with this piece's own changes on top."""
    usual = _BASE_LOOK | _KIND_LOOK.get(item.layer, {}).get(item.category, {})
    return usual | clean_look(own_look(item), item.layer, item.category)
SCALES = ("warmth", "formality", "comfort")

MAX_PHOTO_BYTES = 4 * 1024 * 1024
PHOTO_KINDS = {b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}
EDITABLE = ("name", "layer", "category", "colours", "warmth", "formality", "rain_ok", "seasons", "comfort", "favourite",
            "status", "notes")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def media_dir() -> Path:
    """Where photos live. The preview server points this at its own folder so it never touches the live one."""
    configured = os.getenv("STARSHIP_MEDIA_DIR", "").strip()
    return Path(configured) if configured else Path(__file__).resolve().parents[1] / "media"


def photo_dir() -> Path:
    return media_dir() / "wardrobe"


# ---------------------------------------------------------------- set-up

def seed(session: Session) -> bool:
    """Open the Wardrobe room the first time: its module replaces the set-up placeholder and a dimmed room comes on.
    Never overwrites a choice Marcus made (a room he switched off or already set up stays as it is)."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["wardrobe"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


# ---------------------------------------------------------------- checks

def _list(value) -> list[str]:
    if isinstance(value, str):
        try:
            value = json.loads(value or "[]")
        except ValueError:
            return []
    return [str(item) for item in value or []]


def _check(changes: dict, layer: str) -> None:
    if changes.get("layer") not in (None, "") and changes["layer"] not in LAYERS:
        raise ValueError("Unknown layer.")
    if changes.get("category") not in (None, ""):
        if not layer:
            raise ValueError("Pick the layer before the kind of piece.")
        if changes["category"] not in CATEGORIES[layer]:
            raise ValueError("That kind of piece doesn't fit this layer.")
    if changes.get("colours") is not None and not set(changes["colours"]) <= set(COLOURS):
        raise ValueError("Unknown colour.")
    if changes.get("seasons") is not None and not set(changes["seasons"]) <= set(SEASONS):
        raise ValueError("Unknown season.")
    for key in SCALES:
        if changes.get(key) is not None and not 1 <= int(changes[key]) <= 5:
            raise ValueError(f"{key.title()} goes from 1 to 5.")
    if changes.get("status") is not None and changes["status"] not in STATUSES:
        raise ValueError("Unknown status.")
    look = changes.get("look")
    if look is not None:
        if not isinstance(look, dict):
            raise ValueError("The look should be a set of choices.")
        for key, value in look.items():
            if key == "shade":
                if value not in (None, "") and not (isinstance(value, str) and SHADE.match(value)):
                    raise ValueError("The exact colour should look like #1A2B3C.")
            elif key not in LOOK_OPTIONS or value not in LOOK_OPTIONS[key]:
                raise ValueError("Unknown choice for how it looks.")


def is_tagged(item: WardrobeItem) -> bool:
    """Enough for the outfit engine: what layer it is, what it is, how warm and how dressy."""
    return bool(item.layer and item.category and item.warmth and item.formality)


def _settle_tags(item: WardrobeItem) -> None:
    """Marcus's own edit confirms the tags once they're complete; a gap sends it back to needs_tags."""
    item.tag_state = "confirmed" if is_tagged(item) else "needs_tags"


# ---------------------------------------------------------------- photos

def save_photo(encoded: str, folder: Path | None = None) -> str:
    """Store a base64 photo from the phone and return its new file name. Only JPEG and PNG are accepted."""
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("That photo couldn't be read.") from exc
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        raise ValueError("That photo is too big. Try a smaller one.")
    suffix = next((ext for magic, ext in PHOTO_KINDS.items() if raw.startswith(magic)), None)
    if suffix is None:
        raise ValueError("Photos need to be JPEG or PNG.")
    folder = folder or photo_dir()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(12)}{suffix}"
    (folder / name).write_bytes(raw)
    return name


def photo_path(name: str, folder: Path | None = None) -> Path | None:
    """The file for a stored photo name, or None. Names are only ever ones this module made."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    path = (folder or photo_dir()) / name
    return path if path.is_file() else None


# ---------------------------------------------------------------- items

def add_item(session: Session, *, name: str = "", layer: str = "", category: str = "", colours: list[str] | None = None,
             warmth: int | None = None, formality: int | None = None, rain_ok: bool = False,
             seasons: list[str] | None = None, comfort: int | None = None, favourite: bool = False, notes: str = "",
             photo: str = "", client_id: str = "", look: dict | None = None) -> WardrobeItem:
    """Add a piece. Resending the same phone id returns the one already saved (and never stores the photo twice)."""
    if client_id:
        existing = session.exec(select(WardrobeItem).where(WardrobeItem.client_id == client_id)).first()
        if existing:
            return existing
    if not name.strip() and not photo:
        raise ValueError("Give it a name or a photo.")
    changes = {"layer": layer, "category": category, "colours": colours or [], "seasons": seasons or [],
               "warmth": warmth, "formality": formality, "comfort": comfort, "look": look}
    _check(changes, layer)
    item = WardrobeItem(name=name.strip()[:120], layer=layer, category=category, colours=json.dumps(colours or []),
                        warmth=warmth, formality=formality, rain_ok=rain_ok, seasons=json.dumps(seasons or []),
                        comfort=comfort, favourite=favourite, notes=notes.strip()[:2000], client_id=client_id,
                        room=ROOM, track="life", look=json.dumps(clean_look(look or {}, layer, category)))
    if photo:
        item.photo = save_photo(photo)
    _settle_tags(item)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def edit_item(session: Session, item: WardrobeItem, changes: dict) -> WardrobeItem:
    """Change tags, mark it in the wash, lent, needing repair or ready again, or remove (hide) it. Safe to repeat."""
    layer = changes.get("layer", item.layer) or ""
    if "layer" in changes and changes["layer"] != item.layer and "category" not in changes:
        changes = {**changes, "category": ""}  # a new layer clears a kind that no longer fits
    _check(changes, layer)
    for key in EDITABLE:
        if key not in changes or (changes[key] is None and key not in SCALES):
            continue
        value = changes[key]
        if key in ("colours", "seasons"):
            value = json.dumps(list(dict.fromkeys(value)))
        elif key == "name":
            value = value.strip()[:120]
        elif key == "notes":
            value = value.strip()[:2000]
        setattr(item, key, value)
    if changes.get("look") is not None:
        item.look = json.dumps(clean_look(changes["look"], item.layer, item.category))
    elif "category" in changes or "layer" in changes:
        item.look = json.dumps(clean_look(own_look(item), item.layer, item.category))
    if (changes.get("accept") or any(key in changes for key in ("layer", "category", "warmth", "formality"))
            or item.tag_state != "suggested"):
        _settle_tags(item)
    item.updated_at = _now()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def replace_photo(session: Session, item: WardrobeItem, encoded: str) -> WardrobeItem:
    """A new photo gets a new file; the old file stays on disk (nothing is lost)."""
    item.photo, item.updated_at = save_photo(encoded), _now()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def item_json(item: WardrobeItem) -> dict:
    return {
        "id": item.id, "client_id": item.client_id, "name": item.name or CATEGORIES.get(item.layer, {}).get(item.category, "") or "New piece",
        "photo": f"api/v2/wardrobe/photos/{item.photo}" if item.photo else None,
        "layer": item.layer, "layer_label": LAYERS.get(item.layer, "Not sorted yet"),
        "category": item.category, "category_label": CATEGORIES.get(item.layer, {}).get(item.category, ""),
        "colours": _list(item.colours), "warmth": item.warmth, "formality": item.formality, "rain_ok": item.rain_ok,
        "seasons": _list(item.seasons), "comfort": item.comfort, "favourite": item.favourite, "status": item.status,
        "status_label": STATUSES.get(item.status, item.status), "tag_state": item.tag_state, "notes": item.notes,
        "suggested_by_ai": item.tag_state == "suggested" and bool(item.ai_source),
        "look": full_look(item), "look_own": clean_look(own_look(item), item.layer, item.category),
    }


def items(session: Session, include_removed: bool = False) -> list[WardrobeItem]:
    query = select(WardrobeItem).order_by(WardrobeItem.created_at.desc(), WardrobeItem.id.desc())
    if not include_removed:
        query = query.where(WardrobeItem.status != "removed")
    return list(session.exec(query).all())


def screen(session: Session) -> dict:
    """Everything the Wardrobe room shows, in one request."""
    from . import outfits, wardrobe_gaps, wardrobe_tagging, weather
    every = items(session, include_removed=True)
    shown = [item for item in every if item.status != "removed"]
    room = session.get(Room, ROOM)
    member = crew_seats.member_for(session, room) if room else None
    return {
        "stylist": {"id": member.id, "name": member.name, "role": member.role, "seat": member.seat, "color": member.color} if member else None,
        "items": [item_json(item) for item in shown],
        "removed": [{"id": item.id, "name": item_json(item)["name"]} for item in every if item.status == "removed"],
        "counts": {
            "total": len(shown),
            "available": sum(item.status == "available" for item in shown),
            "wash": sum(item.status == "wash" for item in shown),
            "needs_tags": sum(item.tag_state != "confirmed" for item in shown),
            "suggested": sum(item.tag_state == "suggested" for item in shown),
            "tagging": len(wardrobe_tagging.queue(session)) if wardrobe_tagging.available() else 0,
        },
        "weather": weather.forecast(session) | {"hourly": []},
        "pick": outfits.for_screen(session),
        "saved": outfits.saved(session),
        "wishlist": wardrobe_gaps.wishlist(session),
        "gaps": wardrobe_gaps.gaps(session),
        "layers": LAYERS, "categories": CATEGORIES, "colours": COLOURS, "seasons": SEASONS, "statuses": STATUSES,
        "look_options": LOOK_OPTIONS, "look_keys": LOOK_KEYS, "look_defaults": look_defaults(),
    }


def glance(session: Session) -> dict:
    """The carousel's line for the Wardrobe."""
    shown = items(session)
    if not shown:
        return {"line": "Add your first piece", "detail": "Snap a photo to start the closet", "badge": 0, "highlights": []}
    wash = sum(item.status == "wash" for item in shown)
    to_check = sum(item.tag_state == "suggested" for item in shown)
    untagged = sum(item.tag_state == "needs_tags" for item in shown)
    counts = {key: sum(item.layer == key for item in shown) for key in LAYERS}
    highlights = [{"label": LAYERS[key], "value": str(count), "symbol": "tshirt.fill", "progress": None, "cents": None}
                  for key, count in counts.items() if count][:3]
    detail = " · ".join(part for part in (f"{wash} in the wash" if wash else "",
                                         f"{to_check} to check" if to_check else "", f"{untagged} to tag" if untagged else "") if part)
    return {"line": f"{len(shown)} piece{'s' if len(shown) != 1 else ''}", "detail": detail, "badge": 0, "highlights": highlights}
