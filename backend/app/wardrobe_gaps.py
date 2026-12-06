"""The Wardrobe's gaps and wishlist (Phase 3, slice F). Rules only, no AI, no prices and no buying.

A gap is something the closet is missing for the days it has to cover: nothing for the rain, no dressy shoes, too
few warm tops for winter. Gaps show in the Wardrobe with "Add to wishlist"; "Not now" hides one for six months.
The Stylist sees them too and can mention them in chat.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlmodel import Session, select

from . import day_context, wardrobe
from .models import ChecklistHold, WardrobeItem, WishlistItem

MIN_PIECES = 5  # below this, everything is a gap: wait until the closet has a start
HIDE_FOR = timedelta(days=180)
WARM_TOPS = 3
STATUSES = ("wanted", "got", "removed")


def _hold_key(key: str) -> str:
    return f"wardrobe-gap:{key}"


def _today(session: Session) -> date:
    return datetime.now(timezone.utc).astimezone(day_context.zone_for(session)).date()


def _rules(pieces: list[WardrobeItem]) -> list[dict]:
    """Every gap the closet has, in order of how much it matters day to day."""
    def of(layer: str) -> list[WardrobeItem]:
        return [piece for piece in pieces if piece.layer == layer]

    outer, tops, bottoms, shoes = of("outer"), of("top"), of("bottom"), of("shoes")
    found = []
    if not outer:
        found.append(("outer", "No outer layer", "Nothing to put on when it's cold out.", "Jacket", "outer"))
    if not any(piece.rain_ok for piece in outer):
        found.append(("rain_outer", "Nothing for the rain", "No rain-friendly jacket for wet days.", "Raincoat", "outer"))
    warm = [piece for piece in tops if (piece.warmth or 0) >= 4]
    if len(warm) < WARM_TOPS:
        found.append(("warm_tops", f"Only {len(warm)} warm top{'' if len(warm) == 1 else 's'} for winter",
                      f"At least {WARM_TOPS} means one can be in the wash.", "Warm jumper", "top"))
    if not any((piece.warmth or 5) <= 1 for piece in tops):
        found.append(("light_tops", "Nothing light for hot days", "No light top for a 30° day.", "Light T-shirt", "top"))
    if not any((piece.formality or 0) >= 4 for piece in tops):
        found.append(("smart_top", "No smart top", "Nothing dressy enough for a smart event.", "Collared shirt", "top"))
    if not any((piece.formality or 0) >= 4 for piece in bottoms):
        found.append(("smart_bottom", "No smart trousers", "Nothing dressy enough for a smart event.", "Smart trousers", "bottom"))
    if not any((piece.formality or 0) >= 4 for piece in shoes):
        found.append(("dress_shoes", "No dressy shoes", "Nothing to wear with a smart outfit.", "Dress shoes", "shoes"))
    if not any(piece.rain_ok for piece in shoes):
        found.append(("rain_shoes", "No shoes for the wet", "Nothing that copes with rain.", "Waterproof boots", "shoes"))
    if len(bottoms) < 2:
        found.append(("bottoms", f"Only {len(bottoms)} bottom{'' if len(bottoms) == 1 else 's'}", "One in the wash leaves nothing.", "Jeans", "bottom"))
    return [{"key": key, "title": title, "detail": detail, "suggestion": suggestion, "layer": layer}
            for key, title, detail, suggestion, layer in found]


def gaps(session: Session) -> list[dict]:
    """The closet's gaps, minus any he's hidden. Ones already on the wishlist say so."""
    pieces = [piece for piece in wardrobe.items(session) if piece.tag_state == "confirmed"]
    if len(pieces) < MIN_PIECES:
        return []
    today = _today(session)
    wanted = {row.gap_key: row.id for row in session.exec(select(WishlistItem).where(WishlistItem.status == "wanted")).all() if row.gap_key}
    out = []
    for gap in _rules(pieces):
        hold = session.get(ChecklistHold, _hold_key(gap["key"]))
        if hold and hold.later_until and hold.later_until > today:
            continue
        out.append(gap | {"wishlist_id": wanted.get(gap["key"])})
    return out


def hide(session: Session, key: str) -> None:
    """"Not now": the gap stays quiet for six months."""
    hold = session.get(ChecklistHold, _hold_key(key)) or ChecklistHold(key=_hold_key(key))
    hold.later_until = _today(session) + HIDE_FOR
    session.add(hold)
    session.commit()


# ---------------------------------------------------------------- the wishlist

def _link(link: str) -> str:
    link = link.strip()
    if not link:
        return ""
    if "://" not in link:
        if re.match(r"^[a-z][a-z0-9+.-]*:(?!\d)", link, re.I):  # javascript:, mailto: … (a port number is fine)
            raise ValueError("That link doesn't look like a web address.")
        link = "https://" + link
    parsed = urlparse(link)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("That link doesn't look like a web address.")
    return link[:500]


def wish_json(row: WishlistItem) -> dict:
    return {"id": row.id, "client_id": row.client_id, "name": row.name, "link": row.link, "note": row.note,
            "gap_key": row.gap_key, "status": row.status}


def wishlist(session: Session) -> list[dict]:
    rows = session.exec(select(WishlistItem).where(WishlistItem.status == "wanted").order_by(WishlistItem.created_at, WishlistItem.id)).all()
    return [wish_json(row) for row in rows]


def add(session: Session, *, name: str, link: str = "", note: str = "", gap_key: str = "", client_id: str = "") -> WishlistItem:
    """Safe to resend from the phone's offline queue."""
    if client_id:
        existing = session.exec(select(WishlistItem).where(WishlistItem.client_id == client_id)).first()
        if existing is not None:
            return existing
    name = name.strip()[:120]
    if not name:
        raise ValueError("Give it a name.")
    row = WishlistItem(name=name, link=_link(link), note=note.strip()[:500], gap_key=gap_key.strip()[:40],
                       client_id=client_id[:80], room=wardrobe.ROOM)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def edit(session: Session, wish_id: int, *, name: str | None = None, link: str | None = None, note: str | None = None,
         status: str | None = None) -> WishlistItem:
    row = session.get(WishlistItem, wish_id)
    if row is None:
        raise LookupError("Not on the wishlist")
    if name is not None and name.strip():
        row.name = name.strip()[:120]
    if link is not None:
        row.link = _link(link)
    if note is not None:
        row.note = note.strip()[:500]
    if status is not None:
        if status not in STATUSES:
            raise ValueError("Status must be wanted, got or removed.")
        row.status = status
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def chat_lines(session: Session) -> list[str]:
    """What the Stylist knows about gaps and the wishlist, for chat."""
    lines = []
    found = gaps(session)
    if found:
        lines.append("Gaps in the closet (mention one if it helps; Marcus can add it to his wishlist): "
                     + "; ".join(f"{gap['title']}" + (" (on the wishlist)" if gap["wishlist_id"] else "") for gap in found) + ".")
    wanted = wishlist(session)
    if wanted:
        lines.append("Wishlist: " + ", ".join(row["name"] for row in wanted) + ". No prices or buying.")
    return lines
