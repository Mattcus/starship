"""The outfit engine (Phase 3, slice D): plain rules, a table of example days with the expected pick."""
import json
from datetime import date, datetime, timezone

import pytest

from app import approvals, day_context, outfits, wardrobe
from app.models import CalendarEvent, CalendarRole, EventRule, StyleRule, WearLog
from tests.test_wardrobe import client, db  # noqa: F401  (shared fixtures)

DAY = date(2026, 12, 8)  # a Tuesday

COLD_WET = {"label": "Showers", "coldest_out": 8, "warmest_out": 13, "rain_out": 70, "high": 14, "low": 7}
MILD = {"label": "Partly cloudy", "coldest_out": 17, "warmest_out": 21, "rain_out": 10, "high": 22, "low": 12}
HOT = {"label": "Clear", "coldest_out": 24, "warmest_out": 33, "rain_out": 0, "high": 34, "low": 20}


def piece(db, name, layer, category, warmth, formality, colours=("navy",), comfort=3, rain_ok=False, favourite=False, **extra):
    return wardrobe.add_item(db, name=name, layer=layer, category=category, warmth=warmth, formality=formality,
                             colours=list(colours), comfort=comfort, rain_ok=rain_ok, favourite=favourite, **extra)


@pytest.fixture
def closet(db):
    return {
        "tee": piece(db, "Navy tee", "top", "t_shirt", 1, 2, ("navy",), comfort=4),
        "white_tee": piece(db, "White tee", "top", "t_shirt", 1, 2, ("white",), comfort=4),
        "shirt": piece(db, "Blue oxford shirt", "top", "shirt", 2, 4, ("blue",)),
        "jumper": piece(db, "Grey wool jumper", "top", "jumper", 4, 3, ("grey",)),
        "hoodie": piece(db, "Black hoodie", "top", "hoodie", 3, 1, ("black",), comfort=5),
        "shorts": piece(db, "Tan shorts", "bottom", "shorts", 1, 1, ("tan",), comfort=4),
        "jeans": piece(db, "Dark jeans", "bottom", "jeans", 3, 2, ("denim",)),
        "trousers": piece(db, "Charcoal trousers", "bottom", "trousers", 3, 4, ("grey",)),
        "trackies": piece(db, "Trackpants", "bottom", "trackpants", 3, 1, ("black",), comfort=5),
        "sneakers": piece(db, "White sneakers", "shoes", "sneakers", 2, 2, ("white",), comfort=4),
        "boots": piece(db, "Brown boots", "shoes", "boots", 3, 3, ("brown",), rain_ok=True),
        "dress_shoes": piece(db, "Black dress shoes", "shoes", "dress_shoes", 2, 5, ("black",), comfort=2),
        "raincoat": piece(db, "Navy raincoat", "outer", "raincoat", 3, 2, ("navy",), rain_ok=True),
        "blazer": piece(db, "Navy blazer", "outer", "blazer", 3, 5, ("navy",)),
        "coat": piece(db, "Wool coat", "outer", "coat", 5, 4, ("grey",)),
    }


def names(result, which="pick"):
    outfit = result[which] if which == "pick" else result["alternatives"][which]
    return {piece["slot"]: piece["item"]["name"] for piece in outfit["pieces"]}


def office(db, day=DAY):
    db.add(CalendarRole(calendar_name="Work", role="day_job"))
    db.add(CalendarEvent(external_key=f"w/{day}", uid=f"w{day}", calendar_name="Work", title="Work",
                         start_at=datetime(day.year, day.month, day.day - 1, 22, 0, tzinfo=timezone.utc),
                         end_at=datetime(day.year, day.month, day.day, 6, 0, tzinfo=timezone.utc)))
    db.commit()


def test_cold_wet_office_day_puts_a_rain_layer_on(db, closet):
    office(db)
    result = outfits.build(db, DAY, COLD_WET, "summer")
    assert result["day_type"] == "office" and result["need_outer"]
    picked = names(result)
    assert picked["outer"] in ("Navy raincoat",) and picked["shoes"] == "Brown boots"
    assert picked["bottom"] != "Tan shorts"
    assert "8° start, 70% rain: navy raincoat on" in result["pick"]["reason"]
    assert result["pick"]["warnings"] == []


def test_hot_day_off_keeps_it_light(db, closet):
    result = outfits.build(db, DAY, HOT, "summer")
    assert result["day_type"] == "day_off" and not result["need_outer"]
    picked = names(result)
    assert "outer" not in picked and picked["top"] in ("Navy tee", "White tee") and picked["bottom"] == "Tan shorts"
    assert result["pick"]["reason"] == "Warm out, up to 33°: keep it light"


def test_a_smart_dinner_dresses_the_day_up(db, closet):
    db.add(CalendarEvent(external_key="d", uid="d", calendar_name="Home", title="Anniversary dinner",
                         start_at=datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc), end_at=datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)))
    db.commit()
    outfits.set_dress_level(db, title="Anniversary dinner", level="smart")
    result = outfits.build(db, DAY, MILD, "summer")
    assert result["dress"] == {"level": "smart", "label": "Smart", "event": "Anniversary dinner", "formality": 4}
    picked = names(result)
    assert (picked["top"], picked["bottom"]) == ("Blue oxford shirt", "Charcoal trousers")
    assert picked["shoes"] in ("Black dress shoes", "Brown boots")
    assert result["pick"]["reason"].startswith("Anniversary dinner: smart")


def test_sick_day_goes_comfort_first(db, closet):
    day_context.set_override(db, DAY, "sick")
    result = outfits.build(db, DAY, MILD, "summer")
    picked = names(result)
    assert (picked["top"], picked["bottom"]) == ("Black hoodie", "Trackpants")
    assert result["pick"]["reason"].startswith("Sick day: comfiest first")


def test_what_he_wore_yesterday_ranks_lower(db, closet):
    first = names(outfits.build(db, DAY, HOT, "summer"))["top"]
    worn = closet["tee"] if first == "Navy tee" else closet["white_tee"]
    db.add(WearLog(worn_on="2026-12-07", item_ids=json.dumps([worn.id])))
    db.commit()
    assert names(outfits.build(db, DAY, HOT, "summer"))["top"] != first


def test_only_accepted_ready_pieces_are_used(db, closet):
    wardrobe.edit_item(db, closet["raincoat"], {"status": "wash"})
    closet["hoodie"].tag_state = "suggested"
    db.commit()
    office(db)
    result = outfits.build(db, DAY, COLD_WET, "summer")
    used = {p for outfit in [result["pick"], *result["alternatives"]] for p in outfit["item_ids"]}
    assert closet["raincoat"].id not in used and closet["hoodie"].id not in used


def test_clashing_colours_are_kept_apart(db):
    red = piece(db, "Red tee", "top", "t_shirt", 1, 2, ("red",))
    piece(db, "Pink shorts", "bottom", "shorts", 1, 2, ("pink",), comfort=5, favourite=True)
    piece(db, "Denim shorts", "bottom", "shorts", 1, 2, ("denim",))
    piece(db, "Sneakers", "shoes", "sneakers", 2, 2, ("white",))
    result = outfits.build(db, DAY, HOT, "summer")
    assert names(result) == {"top": "Red tee", "bottom": "Denim shorts", "shoes": "Sneakers"}
    assert red.id in result["pick"]["item_ids"]


def test_missing_pieces_are_named(db):
    piece(db, "Tee", "top", "t_shirt", 1, 2)
    result = outfits.build(db, DAY, HOT, "summer")
    assert result["pick"] is None and result["missing"] == ["a bottom", "shoes"]
    piece(db, "Shorts", "bottom", "shorts", 1, 1)
    result = outfits.build(db, DAY, HOT, "summer")
    assert names(result) == {"top": "Tee", "bottom": "Shorts"} and "No shoes tagged yet" in result["pick"]["warnings"]


def test_no_forecast_dresses_for_the_season(db, closet):
    result = outfits.build(db, DAY, None, "winter")
    assert result["need_outer"] and "outer" in names(result)
    assert result["pick"]["reason"] == "No forecast yet: dressed for winter"


def test_two_alternatives_change_the_main_pieces(db, closet):
    result = outfits.build(db, DAY, MILD, "summer")
    cores = [tuple(sorted(i for i in outfit["item_ids"] if i not in {closet[k].id for k in ("sneakers", "boots", "dress_shoes", "raincoat", "blazer", "coat")}))
             for outfit in [result["pick"], *result["alternatives"]]]
    assert len(result["alternatives"]) == 2 and len(set(cores)) == 3
    assert all(alt["reason"].split(" · ")[0] in {"A bit dressier", "More relaxed", "Comfier", "Another way"} for alt in result["alternatives"])


def test_a_light_outfit_warns_on_a_cold_day(db):
    piece(db, "Tee", "top", "t_shirt", 1, 2)
    piece(db, "Shorts", "bottom", "shorts", 1, 1)
    piece(db, "Sneakers", "shoes", "sneakers", 2, 2)
    result = outfits.build(db, DAY, COLD_WET, "summer")
    assert "Light for 8° while you're out" in result["pick"]["warnings"]
    assert "Could use an outer layer" in result["pick"]["warnings"] and "Nothing for the rain (70%)" in result["pick"]["warnings"]


def test_style_rules_change_the_pick(db, closet):
    outfits.set_rule(db, "colour_mood", "dark")
    picked = names(outfits.build(db, DAY, HOT, "summer"))
    assert picked["top"] == "Navy tee"
    outfits.set_rule(db, "comfort_first", True)
    picked = names(outfits.build(db, DAY, MILD, "summer"))
    assert picked["bottom"] == "Trackpants"
    with pytest.raises(ValueError):
        outfits.set_rule(db, "outer_below", 99)
    with pytest.raises(ValueError):
        outfits.set_rule(db, "made_up", 1)


def test_the_stylists_proposal_changes_nothing_until_approved(db):
    proposal = approvals.build_proposal(db, "suggest_style_rule", {"key": "comfort_first", "value": True,
                                                                  "why": "You keep picking the hoodie.", "created_by": "Sasha"})
    assert proposal["summary"] == "Wardrobe: set Comfort first to on"
    assert outfits.rules(db)["comfort_first"] is False
    approvals.apply_action(db, proposal["action"])
    row = db.exec(outfits.select(StyleRule)).one()
    assert outfits.rules(db)["comfort_first"] is True and (row.set_by, row.why) == ("Sasha", "You keep picking the hoodie.")
    assert "error" in approvals.build_proposal(db, "suggest_style_rule", {"key": "colour_mood", "value": "neon", "why": ""})


def test_a_dress_level_sticks_to_the_title_when_the_calendar_resyncs(db):
    outfits.set_dress_level(db, title="Board meeting", level="formal")
    db.add(CalendarEvent(external_key="moved", uid="m", calendar_name="Home", title="Board Meeting",
                         start_at=datetime(2026, 12, 8, 1, 0, tzinfo=timezone.utc), end_at=datetime(2026, 12, 8, 2, 0, tzinfo=timezone.utc)))
    db.commit()
    event = db.exec(outfits.select(CalendarEvent)).one()
    assert outfits.dress_for(db, event) == "formal"
    outfits.set_dress_level(db, calendar_name="Church", level="smart_casual")
    db.add(CalendarEvent(external_key="c", uid="c", calendar_name="Church", title="Service",
                         start_at=datetime(2026, 12, 8, 1, 0, tzinfo=timezone.utc), end_at=datetime(2026, 12, 8, 2, 0, tzinfo=timezone.utc)))
    db.commit()
    service = db.exec(outfits.select(CalendarEvent).where(CalendarEvent.title == "Service")).one()
    assert outfits.dress_for(db, service) == "smart_casual"
    with pytest.raises(ValueError):
        outfits.set_dress_level(db, title="x y z", level="black_tie")
    assert db.exec(outfits.select(EventRule)).first().dress_level == "formal"


def test_the_api(client, db, closet):
    screen = client.get("/api/v2/wardrobe").json()
    assert screen["pick"]["title"] in ("Today", "Tomorrow") and screen["pick"]["pick"] is not None
    style = client.get("/api/v2/wardrobe/style").json()
    assert {rule["key"] for rule in style["rules"]} == set(outfits.RULES)
    style = client.put("/api/v2/wardrobe/style/rules/colour_mood", json={"value": "light"}).json()
    assert next(r for r in style["rules"] if r["key"] == "colour_mood")["value"] == "light"
    assert client.put("/api/v2/wardrobe/style/rules/outer_below", json={"value": 99}).status_code == 422
    style = client.put("/api/v2/wardrobe/style/dress", json={"calendar_name": "Work", "level": "smart_casual"}).json()
    assert any(c["name"] == "Work" and c["level"] == "smart_casual" for c in style["dress"]["calendars"])
