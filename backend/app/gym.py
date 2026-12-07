"""The Gym (Phase 4, slice F): the training plan, today's workout fitted to the day, logging and the next weight.

- The plan is plain data. The Coach writes it with Marcus in chat (an approval card), or he picks a starter plan.
- Fitted to the day by plain rules: the next day in the rotation, a free slot that fits it, shortened after a short
  night or on a low-energy day, rest on a sick day or once the week's target is met, and an outdoor run checks the rain.
- Progressive overload by plain rules: every rep at a weight two sessions running -> a bit more next time; missed
  twice running -> ease back a step. One miss -> stay.
- A workout is logged on the phone (offline) and sent in one write when it's finished. Nothing here waits on AI.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import build, day_context, health
from .models import CheckIn, Room, TrainingPlan, Workout, WorkoutSet

ROOM = "gym"
PLACES = {"gym": "At a gym", "home": "At home"}
KINDS = {"strength", "run"}
MET = {"strength": 5.0, "run": 9.0}  # rough energy cost per hour, times body weight
DEFAULT_WEIGHT_KG = 80
HITS_TO_GO_UP = 2
MISSES_TO_EASE = 2
LOW_ENERGY = 2
SHORT_SHARE = 0.7  # a shortened workout: about this much of the time, one set fewer
RAINY = 60  # % chance in the slot that makes an outdoor run a poor bet


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _today(session: Session, now: datetime | None = None) -> date:
    return (now or _now()).astimezone(day_context.zone_for(session)).date()


def seed(session: Session) -> bool:
    """Open the Gym the first time, like the Kitchen (D17). A room Marcus switched off stays off."""
    room = session.get(Room, ROOM)
    if room is None or room.setup_status != "not_started" or json.loads(room.modules or "[]") != ["setup"]:
        return False
    room.modules, room.setup_status, room.updated_at = json.dumps(["gym"]), "done", _now()
    if room.state == "dimmed":
        room.state = "on"
    session.add(room)
    session.commit()
    return True


# ---------------------------------------------------------------- the plan as data

def _number(value, low: float, high: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return min(max(number, low), high)


def _words(value, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def clean_plan(data: dict) -> dict:
    """Check a plan from the Coach or a starter. Raises ValueError with a plain reason."""
    days_in = data.get("days") or []
    if not isinstance(days_in, list) or not 1 <= len(days_in) <= 7:
        raise ValueError("A plan needs one to seven workout days.")
    place = data.get("place") if data.get("place") in PLACES else "gym"
    days, keys = [], set()
    for index, raw in enumerate(days_in):
        if not isinstance(raw, dict):
            raise ValueError("Each day needs a name and exercises.")
        kind = raw.get("kind") if raw.get("kind") in KINDS else "strength"
        key = _words(raw.get("key"), 8) or chr(ord("A") + index)
        if key in keys:
            key = chr(ord("A") + index)
        keys.add(key)
        exercises = []
        for item in raw.get("exercises") or []:
            name = _words((item or {}).get("name"), 60)
            if not name:
                continue
            weight = round(_number(item.get("weight_kg"), 0, 500, 0), 2)
            exercises.append({"name": name[0].upper() + name[1:], "sets": int(_number(item.get("sets"), 1, 10, 3)),
                              "reps": int(_number(item.get("reps"), 1, 50, 8)), "weight_kg": weight,
                              "step_kg": round(_number(item.get("step_kg"), 0, 20, 2.5 if weight else 0), 2),
                              "rest_s": int(_number(item.get("rest_s"), 15, 600, 90))})
        if kind == "strength" and not exercises:
            raise ValueError(f"Day {key} needs at least one exercise.")
        days.append({"key": key, "name": _words(raw.get("name"), 40) or f"Day {key}", "kind": kind,
                     "minutes": int(_number(raw.get("minutes"), 10, 180, 45 if kind == "strength" else 30)),
                     "outdoor": bool(raw.get("outdoor")) if kind == "run" else False,
                     "distance_km": round(_number(raw.get("distance_km"), 0, 50, 0), 1) if kind == "run" else 0,
                     "exercises": exercises[:12]})
    equipment = [_words(item, 40) for item in (data.get("equipment") or []) if _words(item, 40)][:20]
    return {"name": _words(data.get("name"), 120) or "Training plan", "goal": _words(data.get("goal"), 300),
            "days_per_week": int(_number(data.get("days_per_week"), 1, 7, len(days))), "place": place,
            "equipment": equipment, "injuries": _words(data.get("injuries"), 500), "days": days}


def active_plan(session: Session) -> TrainingPlan | None:
    return session.exec(select(TrainingPlan).where(TrainingPlan.status == "active").order_by(TrainingPlan.id.desc())).first()


def plan_days(plan: TrainingPlan | None) -> list[dict]:
    if plan is None:
        return []
    try:
        days = json.loads(plan.days or "[]")
    except json.JSONDecodeError:
        return []
    return days if isinstance(days, list) else []


def set_plan(session: Session, data: dict, written_by: str = "you", source: str = "phone") -> TrainingPlan:
    """Make this the active plan. The old one is archived, never deleted, so its history still reads."""
    clean = clean_plan(data)
    for old in session.exec(select(TrainingPlan).where(TrainingPlan.status == "active")).all():
        old.status, old.updated_at = "archived", _now()
        session.add(old)
    row = TrainingPlan(name=clean["name"], goal=clean["goal"], days_per_week=clean["days_per_week"], place=clean["place"],
                       equipment=json.dumps(clean["equipment"]), injuries=clean["injuries"], days=json.dumps(clean["days"]),
                       written_by=written_by[:80], source=source, room=ROOM, track="life")
    session.add(row)
    session.commit()
    session.refresh(row)
    build.follow_plan(session, row.days_per_week)
    return row


def _lift(name: str, sets: int, reps: int, weight: float, step: float = 2.5, rest: int = 90) -> dict:
    return {"name": name, "sets": sets, "reps": reps, "weight_kg": weight, "step_kg": step, "rest_s": rest}


def starter(place: str, days: int) -> dict:
    """A simple, sensible plan to begin with (no AI). Light starting weights; the overload rules take it from there."""
    days = int(_number(days, 2, 4, 3))
    if place == "home":
        a = {"key": "A", "name": "Full body", "minutes": 35, "exercises": [
            _lift("Push-ups", 3, 10, 0, 0, 60), _lift("Goblet squat", 3, 12, 12, 2, 75), _lift("Dumbbell row", 3, 10, 12, 2, 75),
            _lift("Glute bridge", 3, 12, 0, 0, 60), _lift("Plank (seconds)", 3, 30, 0, 0, 45)]}
        b = {"key": "B", "name": "Full body (two)", "minutes": 35, "exercises": [
            _lift("Split squat", 3, 10, 0, 0, 60), _lift("Dumbbell shoulder press", 3, 10, 8, 2, 75),
            _lift("Romanian deadlift (dumbbells)", 3, 10, 14, 2, 75), _lift("Chair dips", 3, 10, 0, 0, 60)]}
        run = {"key": "R", "name": "Easy run", "kind": "run", "minutes": 30, "outdoor": True, "distance_km": 4, "exercises": []}
    else:
        a = {"key": "A", "name": "Upper body", "minutes": 50, "exercises": [
            _lift("Bench press", 3, 8, 40, 2.5, 120), _lift("Lat pulldown", 3, 10, 35, 2.5, 90),
            _lift("Dumbbell shoulder press", 3, 10, 10, 2, 90), _lift("Seated row", 3, 10, 35, 2.5, 90)]}
        b = {"key": "B", "name": "Lower body", "minutes": 50, "exercises": [
            _lift("Squat", 3, 8, 40, 2.5, 150), _lift("Romanian deadlift", 3, 8, 40, 2.5, 120),
            _lift("Leg press", 3, 10, 60, 5, 90), _lift("Plank (seconds)", 3, 30, 0, 0, 45)]}
        run = {"key": "R", "name": "Easy run", "kind": "run", "minutes": 30, "outdoor": True, "distance_km": 4, "exercises": []}
    order = {2: [a, b], 3: [a, b, run], 4: [a, b, run, {**a, "key": "C", "name": a["name"] + " (two)"}]}[days]
    return {"name": f"Starter: {days} days {'at home' if place == 'home' else 'at the gym'}",
            "goal": "Build a steady habit and get a bit stronger each week.", "days_per_week": days,
            "place": place if place in PLACES else "gym", "equipment": [], "injuries": "", "days": order}


# ---------------------------------------------------------------- progressive overload

def next_weight(start: float, step: float, sessions: list[tuple[float, bool]]) -> tuple[float, str, str]:
    """Walk through past sessions (weight, every rep hit) in order. Returns (weight, change, why) for next time."""
    first = "Starting weight from the plan." if start else ""  # a bodyweight move needs no words
    weight, hits, misses, change, why = start, 0, 0, "start", first
    for used, hit in sessions:
        if used != weight:  # he chose another weight; carry on from what he actually lifted
            weight, hits, misses = used, 0, 0
        change, why = "same", "Same again."
        if hit:
            hits, misses = hits + 1, 0
            if step and hits >= HITS_TO_GO_UP:
                weight, hits = round(weight + step, 2), 0
                change, why = "up", f"Every rep, two sessions running. Up {step:g} kg."
            else:
                why = "Every rep last time. Same again; one more like it and it goes up." if step else "Every rep last time."
        else:
            misses, hits = misses + 1, 0
            if step and misses >= MISSES_TO_EASE and weight - step > 0:
                weight, misses = round(weight - step, 2), 0
                change, why = "down", f"Missed reps twice running. Eased back {step:g} kg."
            else:
                why = "Missed a few reps last time. Same weight again."
    return weight, change, why


def _history(session: Session, exercise: str) -> list[tuple[float, bool]]:
    """Done sessions with this exercise, oldest first: (the working weight, whether every set hit its reps)."""
    rows = session.exec(select(WorkoutSet, Workout).where(WorkoutSet.workout_id == Workout.id, WorkoutSet.exercise == exercise,
                                                          Workout.status == "done", Workout.archived.is_(False))
                        .order_by(Workout.day, Workout.id, WorkoutSet.set_no)).all()
    by_workout: dict[int, list[WorkoutSet]] = {}
    for row, workout in rows:
        by_workout.setdefault(workout.id, []).append(row)
    out = []
    for sets in by_workout.values():
        weight = max(row.weight_kg for row in sets)
        hit = all(row.done and row.reps >= row.target_reps for row in sets)
        out.append((weight, hit))
    return out


def suggestions(session: Session, plan_day: dict) -> list[dict]:
    out = []
    for item in plan_day.get("exercises") or []:
        weight, change, why = next_weight(item["weight_kg"], item.get("step_kg") or 0, _history(session, item["name"]))
        out.append({**item, "weight_kg": weight, "change": change, "why": why})
    return out


# ---------------------------------------------------------------- fitting it to the day

def _workouts(session: Session, first: date, last: date, statuses=("done",)) -> list[Workout]:
    return list(session.exec(select(Workout).where(Workout.day >= first, Workout.day <= last, Workout.archived.is_(False),
                                                   Workout.status.in_(statuses)).order_by(Workout.day, Workout.id)).all())


def next_day(session: Session, plan: TrainingPlan) -> dict | None:
    """The next day in the rotation: the one after the last workout done on this plan."""
    days = plan_days(plan)
    if not days:
        return None
    last = session.exec(select(Workout).where(Workout.plan_id == plan.id, Workout.status == "done", Workout.archived.is_(False))
                        .order_by(Workout.day.desc(), Workout.id.desc())).first()
    keys = [day["key"] for day in days]
    index = (keys.index(last.day_key) + 1) % len(days) if last and last.day_key in keys else 0
    return days[index]


def _low_energy_today(session: Session, today: date, zone) -> bool:
    row = session.exec(select(CheckIn).order_by(CheckIn.created_at.desc())).first()
    return bool(row and row.energy <= LOW_ENERGY and _aware(row.created_at).astimezone(zone).date() == today)


def _slot(session: Session, now: datetime, minutes: int, outdoor: bool) -> tuple[dict | None, str]:
    """The first free window today that fits, or for an outdoor run the driest one. Returns (slot, weather words)."""
    from . import schedule, weather
    zone = day_context.zone_for(session)
    today = now.astimezone(zone).date()
    try:
        windows = schedule.Availability(session, now, today).free_windows(today)
    except Exception:
        windows = []
    need = timedelta(minutes=minutes)
    fitting = [(start, start + need) for start, end in windows if end - start >= need]
    if not fitting:
        return None, ""
    if not outdoor:
        start, end = fitting[0]
        return {"start": start.isoformat(), "end": end.isoformat()}, ""
    hourly = weather.forecast(session, now).get("hourly") or []

    def rain(start: datetime, end: datetime) -> int:
        chances = []
        for hour in hourly:
            try:
                stamp = datetime.fromisoformat(hour["time"]).replace(tzinfo=zone)
            except (KeyError, ValueError, TypeError):
                continue
            if start - timedelta(hours=1) < stamp < end and hour.get("rain_chance") is not None:
                chances.append(int(hour["rain_chance"]))
        return max(chances) if chances else -1

    scored = [(rain(start, end), start, end) for start, end in fitting]
    chance, start, end = min(scored, key=lambda item: (item[0], item[1]))
    if chance < 0:
        words = "No forecast for the run yet."
    elif chance >= RAINY:
        words = f"Rain likely ({chance}%) all the free times today. Treadmill, or move it to tomorrow."
    else:
        words = f"Driest free time for the run ({chance}% chance of rain)." if chance else "Dry for the run."
    return {"start": start.isoformat(), "end": end.isoformat()}, words


def fit(session: Session, plan: TrainingPlan, now: datetime | None = None) -> dict:
    """Today's call, by plain rules: go, shorten, rest, done or skipped, and when."""
    now = now or _now()
    zone = day_context.zone_for(session)
    today = now.astimezone(zone).date()
    plan_day = next_day(session, plan)
    monday = today - timedelta(days=today.weekday())
    done_week = _workouts(session, monday, monday + timedelta(days=6))
    todays = _workouts(session, today, today, ("done", "skipped"))
    status, reasons = "go", []
    day_type = day_context.Day(session, today, zone).key
    if any(row.status == "done" for row in todays):
        status, reasons = "done", ["Done for today. Nice work."]
    elif todays:
        status, reasons = "skipped", ["Skipped today. It'll be here tomorrow."]
    elif day_type == "sick":
        status, reasons = "rest", ["Sick day. Rest is part of training; it'll wait."]
    elif len(done_week) >= plan.days_per_week:
        status, reasons = "rest", [f"That's {len(done_week)} this week, your target. Rest, or go again if you feel like it."]
    else:
        if health.poor_sleep(session, today):
            reasons.append("A short night")
        if day_type == "low_energy" or _low_energy_today(session, today, zone):
            reasons.append("low energy today")
        if reasons:
            status = "shorten"
            reasons = [" and ".join(reasons).capitalize() + ", so a shorter one: one set fewer each."]
    minutes = (plan_day or {}).get("minutes") or 45
    if status == "shorten":
        minutes = max(10, int(minutes * SHORT_SHARE))
    slot, weather_words = (None, "")
    if plan_day and status in {"go", "shorten"}:
        slot, weather_words = _slot(session, now, minutes, bool(plan_day.get("outdoor")))
    return {"status": status, "words": reasons[0] if reasons else "Good to go.", "minutes": minutes, "slot": slot,
            "weather": weather_words, "done_this_week": len(done_week), "target": plan.days_per_week}


def session_plan(session: Session, plan_day: dict, shortened: bool) -> list[dict]:
    """The exercises for this session with the suggested weight and the sets to tick (one fewer each when shortened)."""
    out = []
    for item in suggestions(session, plan_day):
        sets = max(1, item["sets"] - 1) if shortened and item["sets"] > 1 else item["sets"]
        out.append({**item, "sets": sets,
                    "set_list": [{"set_no": n + 1, "reps": item["reps"], "weight_kg": item["weight_kg"]} for n in range(sets)]})
    return out


# ---------------------------------------------------------------- logging

def body_weight(session: Session, day: date) -> float:
    from . import kitchen
    kilos, _ = kitchen.weight(session, day)
    return kilos or DEFAULT_WEIGHT_KG


def estimate_kj(kind: str, minutes: int, kilos: float) -> float:
    return round(MET.get(kind, 5.0) * kilos * (minutes / 60) * 4.184)


def save_workout(session: Session, body: dict, now: datetime | None = None) -> Workout:
    """A finished workout from the phone, with its sets. Safe to resend (client_id)."""
    now = now or _now()
    client_id = _words(body.get("client_id"), 120)
    if client_id:
        seen = session.exec(select(Workout).where(Workout.client_id == client_id)).first()
        if seen:
            return seen
    zone = day_context.zone_for(session)
    started = body.get("started_at")
    finished = body.get("finished_at")
    started = datetime.fromisoformat(started) if isinstance(started, str) else started
    finished = datetime.fromisoformat(finished) if isinstance(finished, str) else finished
    started = _aware(started) if started else None
    finished = _aware(finished) if finished else None
    day = body.get("day")
    day = date.fromisoformat(day) if isinstance(day, str) else day or (started or now).astimezone(zone).date()
    kind = body.get("kind") if body.get("kind") in KINDS else "strength"
    minutes = body.get("minutes")
    if not minutes and started and finished:
        minutes = (finished - started).total_seconds() / 60
    minutes = int(_number(minutes, 0, 600, 0))
    sets = body.get("sets") or []
    if kind == "strength" and not any((item or {}).get("done") for item in sets):
        raise ValueError("Tick at least one set to log the workout.")
    plan = active_plan(session)
    row = Workout(day=day, plan_id=body.get("plan_id") or (plan.id if plan else None), day_key=_words(body.get("day_key"), 8),
                  name=_words(body.get("name"), 120) or "Workout", kind=kind, status="done", shortened=bool(body.get("shortened")),
                  started_at=started, finished_at=finished, minutes=minutes, note=_words(body.get("note"), 500),
                  client_id=client_id, room=ROOM, track="life")
    row.kj = estimate_kj(kind, minutes, body_weight(session, day))
    session.add(row)
    session.commit()
    session.refresh(row)
    for index, item in enumerate(sets[:120]):
        name = _words((item or {}).get("exercise"), 120)
        if not name:
            continue
        session.add(WorkoutSet(workout_id=row.id, exercise=name, set_no=int(_number(item.get("set_no"), 1, 50, index + 1)),
                               target_reps=int(_number(item.get("target_reps"), 0, 100, 0)),
                               reps=int(_number(item.get("reps"), 0, 100, 0)), weight_kg=round(_number(item.get("weight_kg"), 0, 500, 0), 2),
                               done=bool(item.get("done"))))
    session.commit()
    return row


def skip(session: Session, day_key: str = "", note: str = "", client_id: str = "", now: datetime | None = None) -> Workout:
    """Skip today's workout. The rotation stays where it was, so the same one comes up next time."""
    client_id = _words(client_id, 120)
    if client_id:
        seen = session.exec(select(Workout).where(Workout.client_id == client_id)).first()
        if seen:
            return seen
    plan = active_plan(session)
    row = Workout(day=_today(session, now), plan_id=plan.id if plan else None, day_key=_words(day_key, 8), name="Skipped",
                  status="skipped", note=_words(note, 500), client_id=client_id, room=ROOM, track="life")
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def remove(session: Session, row: Workout) -> None:
    row.archived = True  # hidden, never deleted
    session.add(row)
    session.commit()


def kj_on(session: Session, day: date) -> float:
    """What logged workouts burnt that day (the Kitchen's gauge uses this or Apple Health's, whichever is more)."""
    return sum(row.kj for row in _workouts(session, day, day))


# ---------------------------------------------------------------- the screen

def plan_json(plan: TrainingPlan | None) -> dict | None:
    if plan is None:
        return None
    return {"id": plan.id, "name": plan.name, "goal": plan.goal, "days_per_week": plan.days_per_week, "place": plan.place,
            "place_label": PLACES.get(plan.place, plan.place), "injuries": plan.injuries, "written_by": plan.written_by,
            "days": plan_days(plan)}


def workout_json(session: Session, row: Workout) -> dict:
    sets = session.exec(select(WorkoutSet).where(WorkoutSet.workout_id == row.id).order_by(WorkoutSet.id)).all()
    done = [item for item in sets if item.done]
    return {"id": row.id, "day": row.day.isoformat(), "name": row.name, "kind": row.kind, "status": row.status,
            "shortened": row.shortened, "minutes": row.minutes, "kj": round(row.kj), "sets_done": len(done),
            "exercises": list(dict.fromkeys(item.exercise for item in sets)),
            "top": [{"exercise": name, "weight_kg": max(item.weight_kg for item in done if item.exercise == name)}
                    for name in dict.fromkeys(item.exercise for item in done)][:6]}


def screen(session: Session, now: datetime | None = None) -> dict:
    now = now or _now()
    today = _today(session, now)
    plan = active_plan(session)
    monday = today - timedelta(days=today.weekday())
    week_rows = _workouts(session, monday, monday + timedelta(days=6))
    nxt = None
    if plan:
        plan_day = next_day(session, plan)
        if plan_day:
            today_fit = fit(session, plan, now)
            nxt = {**{k: v for k, v in plan_day.items() if k != "exercises"}, "fit": today_fit,
                   "exercises": session_plan(session, plan_day, today_fit["status"] == "shorten")}
    recent = session.exec(select(Workout).where(Workout.archived.is_(False)).order_by(Workout.day.desc(), Workout.id.desc()).limit(8)).all()
    return {
        "date": today.isoformat(),
        "plan": plan_json(plan),
        "next": nxt,
        "week": {"done": len(week_rows), "target": plan.days_per_week if plan else 0,
                 "days": [{"day": (monday + timedelta(days=i)).isoformat(), "label": (monday + timedelta(days=i)).strftime("%a")[0],
                           "done": any(row.day == monday + timedelta(days=i) for row in week_rows)} for i in range(7)]},
        "recent": [workout_json(session, row) for row in recent],
        "places": [{"key": key, "label": label} for key, label in PLACES.items()],
        "kj_today": round(kj_on(session, today)),
        "weight_kg": body_weight(session, today),
        "build": build.screen_json(session, now),
        "generated_at": now.isoformat(),
    }


def glance(session: Session) -> dict:
    plan = active_plan(session)
    if plan is None:
        return {"line": "Set up your training plan", "detail": "With Rafe in chat, or start simple", "badge": 0, "highlights": []}
    today_fit = fit(session, plan)
    plan_day = next_day(session, plan)
    line = {"done": "Done for today", "rest": "Rest day", "skipped": "Skipped today"}.get(
        today_fit["status"], f"Next: {plan_day['name']}" if plan_day else "Training")
    highlights = [{"label": "This week", "value": f"{today_fit['done_this_week']} of {today_fit['target']}", "symbol": "figure.strengthtraining.traditional",
                   "progress": min(100, int(100 * today_fit["done_this_week"] / max(today_fit["target"], 1))), "cents": None}]
    return {"line": line, "detail": today_fit["words"], "badge": 0, "highlights": highlights}


def chat_context(session: Session) -> str:
    """For the Coach's chat: the plan, what's next and the suggested weights, and recent workouts."""
    plan = active_plan(session)
    if plan is None:
        return ("No training plan yet. To set one up, ask Marcus (a few short questions, not all at once): his goal, how many days a "
                "week, gym or home, what equipment, and any injuries. Then call propose_training_plan with plain starting weights "
                "he can lift comfortably. He can also pick a starter plan in the Gym without you.")
    days = "; ".join(f"{day['key']} {day['name']} ({', '.join(f'''{item['name']} {item['sets']}x{item['reps']}@{item['weight_kg']:g}kg''' for item in day['exercises']) or day['kind']})"
                     for day in plan_days(plan))
    today_fit = fit(session, plan)
    plan_day = next_day(session, plan)
    nxt = ", ".join(f"{item['name']} {item['weight_kg']:g} kg ({item['change']})" for item in suggestions(session, plan_day)) if plan_day else ""
    recent = ", ".join(f"{row.day.isoformat()} {row.name} ({row.status})" for row in
                       session.exec(select(Workout).where(Workout.archived.is_(False)).order_by(Workout.day.desc()).limit(5)).all()) or "none yet"
    return (f"Plan '{plan.name}' ({plan.days_per_week} days a week, {PLACES.get(plan.place, plan.place).lower()}; goal: {plan.goal or 'not set'}; "
            f"injuries: {plan.injuries or 'none'}). Days: {days}. Next: {plan_day['name'] if plan_day else '-'}; today: {today_fit['status']} "
            f"({today_fit['words']}). Suggested weights: {nxt or '-'}. Recent workouts: {recent}. "
            "To change the plan, call propose_training_plan with the whole new plan; Marcus approves it. Weights go up by the plain rules, not by you.")
