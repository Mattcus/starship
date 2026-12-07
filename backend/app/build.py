"""The Gym's build tracker (Phase 4, slice G): tape measurements, weigh-ins, key lifts and consistency, placed on a
game-style scale (average -> athletic -> muscular). Plain formulas, no AI, and always labelled as a guess.

- Body fat: the US Navy tape method (waist, neck and height; hips too for the female formula).
- Lean mass = weight x (1 - body fat). Lean-mass index (FFMI) = lean kg / height m squared, normalised to 1.8 m.
- Strength: the best estimated one-rep max (Epley) of each key lift in the last 8 weeks, against body weight.
- Consistency: workouts done in the last 4 weeks against the plan's target.
- The scale shows a trend by week, not a daily judgement.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import day_context, health
from .models import BodyMeasure, Goal, Workout, WorkoutSet

ROOM = "gym"
# kind: (label, unit, lowest, highest)
KINDS = {
    "weight": ("Weight", "kg", 30, 300),
    "waist": ("Waist", "cm", 40, 200),
    "neck": ("Neck", "cm", 20, 70),
    "hips": ("Hips", "cm", 50, 200),
    "chest": ("Chest", "cm", 50, 200),
    "arm": ("Arm", "cm", 15, 70),
    "thigh": ("Thigh", "cm", 30, 100),
}
LIFT_WEEKS = 8
CONSISTENCY_WEEKS = 4
TREND_WEEKS = 12
TREND_COMPARE = 4  # weeks back for "building" or "slipping"
TREND_STEP = 2  # points on the scale that count as a change
TIERS = ((0, "Average"), (33, "Athletic"), (66, "Muscular"))
# Anchors (average, athletic, muscular) for each part of the scale
FFMI = {"male": (18.0, 20.5, 23.0), "female": (14.5, 16.5, 19.0)}
LIFTS = {  # key: (label, ratios to body weight for a man; a woman's are FEMALE_SHARE of these)
    "bench": ("Bench press", (0.75, 1.0, 1.5)),
    "squat": ("Squat", (1.0, 1.5, 2.0)),
    "deadlift": ("Deadlift", (1.25, 1.75, 2.5)),
    "press": ("Overhead press", (0.5, 0.7, 1.0)),
}
FEMALE_SHARE = 0.65
WEIGHTS = {"lean": 0.45, "strength": 0.4, "consistency": 0.15}
CONSISTENCY_TOP = 80  # a perfect month of training is worth this much on the scale by itself
WORKOUT_GOAL = "workouts_week"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today(session: Session, now: datetime | None = None) -> date:
    return (now or _now()).astimezone(day_context.zone_for(session)).date()


# ---------------------------------------------------------------- measurements

def add_measure(session: Session, body: dict, now: datetime | None = None) -> BodyMeasure:
    """A tape measurement or weigh-in. Safe to resend (client_id). A weigh-in also becomes the Kitchen's typed weight."""
    client_id = str(body.get("client_id") or "")[:120]
    if client_id:
        found = session.exec(select(BodyMeasure).where(BodyMeasure.client_id == client_id)).first()
        if found:
            return found
    kind = str(body.get("kind") or "")
    if kind not in KINDS:
        raise ValueError("Pick what you measured.")
    label, unit, low, high = KINDS[kind]
    try:
        value = float(body.get("value"))
    except (TypeError, ValueError):
        raise ValueError(f"{label} needs a number.") from None
    if not low <= value <= high:
        raise ValueError(f"{label} should be between {low} and {high} {unit}.")
    day = body.get("day")
    day = date.fromisoformat(day) if isinstance(day, str) and day else (day if isinstance(day, date) else _today(session, now))
    row = BodyMeasure(day=day, kind=kind, value=round(value, 1), note=str(body.get("note") or "")[:200], client_id=client_id,
                      room=ROOM, track="life", source=str(body.get("source") or "phone")[:20])
    session.add(row)
    session.commit()
    session.refresh(row)
    if kind == "weight" and day >= _today(session, now) - timedelta(days=1):
        from . import kitchen
        kitchen.set_profile(session, {"weight_kg": row.value})
    return row


def remove_measure(session: Session, row: BodyMeasure) -> None:
    row.archived = True
    session.add(row)
    session.commit()


def _series(session: Session, kind: str) -> list[tuple[date, float]]:
    rows = session.exec(select(BodyMeasure).where(BodyMeasure.kind == kind, BodyMeasure.archived.is_(False))
                        .order_by(BodyMeasure.day, BodyMeasure.id)).all()
    by_day: dict[date, float] = {}
    for row in rows:  # the last one entered on a day stands
        by_day[row.day] = row.value
    return sorted(by_day.items())


def _weights(session: Session) -> list[tuple[date, float]]:
    """Weigh-ins from the Gym and Apple Health together. On the same day, the Gym's number stands."""
    from .models import HealthDay
    merged = {row.day: row.value for row in session.exec(select(HealthDay).where(HealthDay.kind == "weight_kg")).all()}
    merged.update(dict(_series(session, "weight")))
    return sorted(merged.items())


def _as_of(series: list[tuple[date, float]], day: date) -> float | None:
    value = None
    for when, number in series:
        if when > day:
            break
        value = number
    return value


# ---------------------------------------------------------------- formulas

def navy_body_fat(body: str, height_cm: float | None, waist: float | None, neck: float | None,
                  hips: float | None = None) -> float | None:
    """US Navy tape estimate of body fat (%), metric form. None when a number is missing or doesn't make sense."""
    if not (height_cm and waist and neck):
        return None
    try:
        if body == "female":
            if not hips or waist + hips - neck <= 0:
                return None
            value = 495 / (1.29579 - 0.35004 * math.log10(waist + hips - neck) + 0.22100 * math.log10(height_cm)) - 450
        else:
            if waist - neck <= 0:
                return None
            value = 495 / (1.0324 - 0.19077 * math.log10(waist - neck) + 0.15456 * math.log10(height_cm)) - 450
    except (ValueError, ZeroDivisionError):
        return None
    return round(value, 1) if 2 <= value <= 60 else None


def lean_mass(weight_kg: float | None, body_fat: float | None) -> float | None:
    if not weight_kg or body_fat is None:
        return None
    return round(weight_kg * (1 - body_fat / 100), 1)


def ffmi(lean_kg: float | None, height_cm: float | None) -> float | None:
    """Lean-mass index normalised to 1.8 m, so tall and short people compare fairly."""
    if not lean_kg or not height_cm:
        return None
    metres = height_cm / 100
    return round(lean_kg / metres ** 2 + 6.1 * (1.8 - metres), 1)


def one_rep_max(weight_kg: float, reps: int) -> float:
    """Epley's estimate. A single is itself; more than 12 reps says little about a max, so it's capped there."""
    if weight_kg <= 0 or reps <= 0:
        return 0
    return weight_kg if reps == 1 else weight_kg * (1 + min(reps, 12) / 30)


def lift_key(exercise: str) -> str | None:
    name = exercise.strip().lower()
    if "dumbbell" in name or "incline" in name or "romanian" in name or "split" in name:
        return None
    if name in ("bench press", "barbell bench press", "flat bench press"):
        return "bench"
    if name in ("squat", "back squat", "barbell squat", "front squat"):
        return "squat"
    if name in ("deadlift", "conventional deadlift", "barbell deadlift", "sumo deadlift"):
        return "deadlift"
    if name in ("overhead press", "barbell overhead press", "military press", "standing press"):
        return "press"
    return None


def position(value: float, anchors: tuple[float, float, float]) -> int:
    """Where a value sits on the 0-100 scale: average at 33, athletic at 66, muscular at 100."""
    low, mid, high = anchors
    if value >= high:
        return 100
    if value >= mid:
        return round(66 + 34 * (value - mid) / (high - mid))
    if value >= low:
        return round(33 + 33 * (value - low) / (mid - low))
    return max(0, round(33 * (1 - (low - value) / (mid - low))))


def tier(score: int) -> str:
    name = TIERS[0][1]
    for floor, label in TIERS:
        if score >= floor:
            name = label
    return name


# ---------------------------------------------------------------- the scale

def _lifts(session: Session, since: date, until: date) -> dict[str, tuple[float, date]]:
    """The best estimated max of each key lift in the window: {key: (kg, day)}."""
    rows = session.exec(select(WorkoutSet, Workout).where(WorkoutSet.workout_id == Workout.id, WorkoutSet.done.is_(True),
                                                          Workout.status == "done", Workout.archived.is_(False),
                                                          Workout.day >= since, Workout.day <= until)).all()
    best: dict[str, tuple[float, date]] = {}
    for item, workout in rows:
        key = lift_key(item.exercise)
        if not key:
            continue
        estimate = one_rep_max(item.weight_kg, item.reps)
        if estimate > best.get(key, (0, workout.day))[0]:
            best[key] = (estimate, workout.day)
    return best


def _done_between(session: Session, first: date, last: date) -> int:
    return len(session.exec(select(Workout.id).where(Workout.status == "done", Workout.archived.is_(False),
                                                     Workout.day >= first, Workout.day <= last)).all())


def _target(session: Session) -> int:
    from . import gym
    plan = gym.active_plan(session)
    return plan.days_per_week if plan else 3


def _profile(session: Session):
    from . import kitchen
    return kitchen.profile(session)


def score_on(session: Session, day: date, weights: list[tuple[date, float]] | None = None,
             tape: dict[str, list[tuple[date, float]]] | None = None) -> dict:
    """The scale as it stood on `day`: each part that has numbers, and the score from those."""
    prof = _profile(session)
    body = prof.body if prof.body in FFMI else "male"
    weights = weights if weights is not None else _weights(session)
    tape = tape if tape is not None else {kind: _series(session, kind) for kind in ("waist", "neck", "hips")}
    weight_kg = _as_of(weights, day) or prof.weight_kg
    fat = navy_body_fat(body, prof.height_cm, _as_of(tape["waist"], day), _as_of(tape["neck"], day), _as_of(tape["hips"], day))
    lean = lean_mass(weight_kg, fat)
    index = ffmi(lean, prof.height_cm)
    parts: list[dict] = []
    if index is not None:
        parts.append({"key": "lean", "label": "Lean mass", "value": f"Index {index:g}", "position": position(index, FFMI[body])})
    lifts = []
    if weight_kg:
        share = FEMALE_SHARE if body == "female" else 1
        for key, (kilos, when) in _lifts(session, day - timedelta(weeks=LIFT_WEEKS), day).items():
            label, ratios = LIFTS[key]
            ratio = kilos / weight_kg
            lifts.append({"key": key, "label": label, "max_kg": round(kilos * 2) / 2, "ratio": round(ratio, 2), "day": when.isoformat(),
                          "position": position(ratio, tuple(r * share for r in ratios))})
        lifts.sort(key=lambda row: list(LIFTS).index(row["key"]))
    if lifts:
        parts.append({"key": "strength", "label": "Strength", "value": ", ".join(f"{row['label']} {row['ratio']:g}×" for row in lifts),
                      "position": round(sum(row["position"] for row in lifts) / len(lifts))})
    target = _target(session) * CONSISTENCY_WEEKS
    done = _done_between(session, day - timedelta(weeks=CONSISTENCY_WEEKS) + timedelta(days=1), day)
    if done or parts:
        parts.append({"key": "consistency", "label": "Consistency", "value": f"{done} of {target} workouts in 4 weeks",
                      "position": round(CONSISTENCY_TOP * min(1, done / max(target, 1)))})
    total = sum(WEIGHTS[part["key"]] for part in parts)
    score = round(sum(WEIGHTS[part["key"]] * part["position"] for part in parts) / total) if total else None
    return {"score": score, "parts": parts, "lifts": lifts, "body_fat": fat, "lean_kg": lean, "ffmi": index, "weight_kg": weight_kg}


def trend(session: Session, today: date) -> list[dict]:
    """The score at the end of each of the last weeks (this week up to today). Weeks with no numbers are left out."""
    weights = _weights(session)
    tape = {kind: _series(session, kind) for kind in ("waist", "neck", "hips")}
    sunday = today + timedelta(days=6 - today.weekday())
    points = []
    for back in range(TREND_WEEKS - 1, -1, -1):
        day = min(today, sunday - timedelta(weeks=back))
        score = score_on(session, day, weights, tape)["score"]
        if score is not None:
            points.append({"day": day.isoformat(), "score": score})
    return points


def direction(points: list[dict]) -> str:
    if len(points) < 2:
        return "new"
    now = points[-1]
    then = next((p for p in points if date.fromisoformat(p["day"]) >= date.fromisoformat(now["day"]) - timedelta(weeks=TREND_COMPARE)),
                points[0])
    change = now["score"] - then["score"]
    return "up" if change >= TREND_STEP else "down" if change <= -TREND_STEP else "steady"


DIRECTION_WORDS = {"new": "Your first reading. The trend shows after a few weeks.", "up": "Building over the last month.",
                   "steady": "Holding steady over the last month.", "down": "Dipped a little this month. Trends wobble; keep going."}


def needs(session: Session) -> list[str]:
    """What's missing for the body-fat estimate, in the order to ask for it."""
    prof = _profile(session)
    missing = []
    if not prof.height_cm:
        missing.append("height")
    if prof.body not in FFMI:
        missing.append("body")
    latest = {kind: _series(session, kind) for kind in ("waist", "neck", "hips")}
    if not latest["waist"]:
        missing.append("waist")
    if not latest["neck"]:
        missing.append("neck")
    if prof.body == "female" and not latest["hips"]:
        missing.append("hips")
    if not _weights(session) and not prof.weight_kg:
        missing.append("weight")
    return missing


def measures_json(session: Session, today: date) -> list[dict]:
    out = []
    for kind, (label, unit, _, _) in KINDS.items():
        series = _weights(session) if kind == "weight" else _series(session, kind)
        if not series:
            continue
        last_day, last = series[-1]
        before = _as_of(series, last_day - timedelta(weeks=TREND_COMPARE))
        rows = session.exec(select(BodyMeasure).where(BodyMeasure.kind == kind, BodyMeasure.archived.is_(False))
                            .order_by(BodyMeasure.day.desc(), BodyMeasure.id.desc()).limit(1)).first()
        out.append({"kind": kind, "label": label, "unit": unit, "value": last, "day": last_day.isoformat(),
                    "change": round(last - before, 1) if before is not None else None,
                    "points": [{"day": d.isoformat(), "value": v} for d, v in series[-TREND_WEEKS:]],
                    "last_id": rows.id if rows and rows.day == last_day else None})
    return out


def goal_row(session: Session) -> Goal | None:
    return session.exec(select(Goal).where(Goal.tracks == WORKOUT_GOAL, Goal.status == "active")).first()


def week_done(session: Session, today: date) -> int:
    monday = today - timedelta(days=today.weekday())
    return _done_between(session, monday, monday + timedelta(days=6))


def add_goal(session: Session) -> Goal:
    """Marcus's own tap in the Gym: a Health goal on the Bridge that his workouts fill in each week."""
    row = goal_row(session)
    target = _target(session)
    if row is None:
        row = Goal(title=f"Train {target} times a week", area="wellbeing", tracks=WORKOUT_GOAL, target_value=float(target),
                   metric_label="workouts this week", why="Look after the body.", room=ROOM, track="life")
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def follow_plan(session: Session, days_per_week: int) -> None:
    """A new plan moves the Health goal's weekly target with it."""
    row = goal_row(session)
    if row is not None and row.target_value != days_per_week:
        row.target_value = float(days_per_week)
        row.title = f"Train {days_per_week} times a week"
        session.add(row)
        session.commit()


def screen_json(session: Session, now: datetime | None = None) -> dict:
    today = _today(session, now)
    current = score_on(session, today)
    points = trend(session, today)
    prof = _profile(session)
    way = direction(points)
    score = current["score"]
    return {
        "score": score,
        "tier": tier(score) if score is not None else None,
        "tiers": [{"floor": floor, "label": label} for floor, label in TIERS],
        "direction": way,
        "words": DIRECTION_WORDS[way] if score is not None else "Add a few measurements and lifts to place yourself on the scale.",
        "parts": current["parts"],
        "lifts": current["lifts"],
        "estimate": {"body_fat": current["body_fat"], "lean_kg": current["lean_kg"], "ffmi": current["ffmi"],
                     "weight_kg": current["weight_kg"], "height_cm": prof.height_cm, "body": prof.body},
        "trend": points,
        "measures": measures_json(session, today),
        "kinds": [{"key": key, "label": label, "unit": unit} for key, (label, unit, _, _) in KINDS.items()],
        "needs": needs(session),
        "goal_on_bridge": goal_row(session) is not None,
    }
