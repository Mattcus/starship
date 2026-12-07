"""The Gym's exercise library and equipment (Phase 4, plan editor). Plain data and plain rules, no AI.

Each exercise has a movement pattern and the equipment it needs. When a place is missing something, an exercise is
swapped for the first one in the same pattern that fits, so a plan follows Marcus between the gym and home.
Exercises not in the library (say, one the Coach or Marcus typed) are left alone: we don't know what they need.
"""
from __future__ import annotations

EQUIPMENT = {
    "barbell": "Barbell and plates",
    "rack": "Squat rack",
    "bench": "Bench",
    "dumbbells": "Dumbbells",
    "kettlebell": "Kettlebell",
    "cable": "Cable machine",
    "machines": "Leg press and other machines",
    "pullup": "Pull-up bar",
    "bands": "Resistance bands",
}
GYM_DEFAULT = list(EQUIPMENT)
HOME_DEFAULT = ["dumbbells"]

PATTERNS = {
    "push_h": "Chest push",
    "push_v": "Shoulder push",
    "pull_v": "Pull down",
    "pull_h": "Row",
    "squat": "Squat",
    "hinge": "Hinge",
    "glute": "Glutes",
    "lunge": "Single leg",
    "core": "Core",
    "triceps": "Arms (push)",
    "biceps": "Arms (pull)",
}


def _x(name, pattern, needs=(), weight=0.0, step=0.0, sets=3, reps=10, rest=60) -> dict:
    return {"name": name, "pattern": pattern, "needs": list(needs), "weight_kg": weight, "step_kg": step,
            "sets": sets, "reps": reps, "rest_s": rest}


# In order of preference within each pattern: the first that fits is picked.
LIBRARY = [
    _x("Bench press", "push_h", ["barbell", "bench"], 40, 2.5, 3, 8, 120),
    _x("Dumbbell bench press", "push_h", ["dumbbells", "bench"], 14, 2, 3, 10, 90),
    _x("Machine chest press", "push_h", ["machines"], 30, 2.5, 3, 10, 90),
    _x("Push-ups", "push_h", [], 0, 0, 3, 10, 60),
    _x("Band chest press", "push_h", ["bands"], 0, 0, 3, 12, 60),
    _x("Dumbbell shoulder press", "push_v", ["dumbbells"], 10, 2, 3, 10, 90),
    _x("Overhead press", "push_v", ["barbell"], 30, 2.5, 3, 8, 120),
    _x("Kettlebell press", "push_v", ["kettlebell"], 12, 4, 3, 8, 90),
    _x("Pike push-ups", "push_v", [], 0, 0, 3, 8, 60),
    _x("Band shoulder press", "push_v", ["bands"], 0, 0, 3, 12, 60),
    _x("Lat pulldown", "pull_v", ["cable"], 35, 2.5, 3, 10, 90),
    _x("Pull-ups", "pull_v", ["pullup"], 0, 0, 3, 5, 120),
    _x("Band pulldown", "pull_v", ["bands"], 0, 0, 3, 12, 60),
    _x("Seated row", "pull_h", ["cable"], 35, 2.5, 3, 10, 90),
    _x("Barbell row", "pull_h", ["barbell"], 40, 2.5, 3, 8, 90),
    _x("Dumbbell row", "pull_h", ["dumbbells"], 12, 2, 3, 10, 75),
    _x("Kettlebell row", "pull_h", ["kettlebell"], 12, 4, 3, 10, 75),
    _x("Band row", "pull_h", ["bands"], 0, 0, 3, 12, 60),
    _x("Table row", "pull_h", [], 0, 0, 3, 8, 60),
    _x("Squat", "squat", ["barbell", "rack"], 40, 2.5, 3, 8, 150),
    _x("Leg press", "squat", ["machines"], 60, 5, 3, 10, 90),
    _x("Goblet squat", "squat", ["dumbbells"], 12, 2, 3, 12, 75),
    _x("Kettlebell goblet squat", "squat", ["kettlebell"], 12, 4, 3, 12, 75),
    _x("Bodyweight squat", "squat", [], 0, 0, 3, 15, 60),
    _x("Romanian deadlift", "hinge", ["barbell"], 40, 2.5, 3, 8, 120),
    _x("Romanian deadlift (dumbbells)", "hinge", ["dumbbells"], 14, 2, 3, 10, 75),
    _x("Deadlift", "hinge", ["barbell"], 60, 5, 3, 5, 150),
    _x("Kettlebell swing", "hinge", ["kettlebell"], 16, 4, 3, 15, 60),
    _x("Single-leg hip hinge", "hinge", [], 0, 0, 3, 10, 60),
    _x("Glute bridge", "glute", [], 0, 0, 3, 12, 60),
    _x("Hip thrust", "glute", ["barbell", "bench"], 40, 5, 3, 10, 90),
    _x("Split squat", "lunge", [], 0, 0, 3, 10, 60),
    _x("Dumbbell lunge", "lunge", ["dumbbells"], 10, 2, 3, 10, 75),
    _x("Step-ups", "lunge", [], 0, 0, 3, 10, 60),
    _x("Plank (seconds)", "core", [], 0, 0, 3, 30, 45),
    _x("Dead bug", "core", [], 0, 0, 3, 10, 45),
    _x("Cable crunch", "core", ["cable"], 20, 2.5, 3, 12, 60),
    _x("Hanging knee raise", "core", ["pullup"], 0, 0, 3, 10, 60),
    _x("Chair dips", "triceps", [], 0, 0, 3, 10, 60),
    _x("Triceps pushdown", "triceps", ["cable"], 15, 2.5, 3, 12, 60),
    _x("Dumbbell curl", "biceps", ["dumbbells"], 8, 2, 3, 12, 60),
    _x("Cable curl", "biceps", ["cable"], 15, 2.5, 3, 12, 60),
    _x("Band curl", "biceps", ["bands"], 0, 0, 3, 15, 60),
]
BY_NAME = {item["name"].lower(): item for item in LIBRARY}


def clean_equipment(items) -> list[str]:
    return [key for key in EQUIPMENT if key in set(items or [])]


def find(name: str) -> dict | None:
    return BY_NAME.get((name or "").strip().lower())


def fits(item: dict, equipment) -> bool:
    return set(item["needs"]) <= set(equipment)


def options(pattern: str, equipment, skip=()) -> list[dict]:
    taken = {name.lower() for name in skip}
    return [item for item in LIBRARY if item["pattern"] == pattern and fits(item, equipment) and item["name"].lower() not in taken]


def as_exercise(item: dict, sets: int | None = None, reps: int | None = None, rest: int | None = None) -> dict:
    """A plan exercise from a library entry. Keeps his sets and reps when swapping; the weight follows the new kit."""
    return {"name": item["name"], "sets": sets or item["sets"], "reps": reps or item["reps"], "weight_kg": item["weight_kg"],
            "step_kg": item["step_kg"], "rest_s": rest or item["rest_s"]}


# If nothing in the same pattern is left, the nearest one.
NEAREST = {"squat": "lunge", "lunge": "squat", "hinge": "glute", "glute": "hinge", "pull_v": "pull_h", "pull_h": "pull_v",
           "push_v": "push_h", "push_h": "push_v", "triceps": "push_h", "biceps": "pull_h", "core": "core"}


def fit_day(day: dict, equipment) -> tuple[dict, list[str]]:
    """Swap each exercise the place can't do for one in the same pattern it can (or the nearest pattern, once the
    same-pattern ones are used). Returns (the day, 'old → new' lines)."""
    if day.get("kind") == "run":
        return day, []
    out = list(day.get("exercises") or [])
    swaps: dict[int, str] = {}
    for nearest in (False, True):
        for index, item in enumerate(out):
            known = find(item["name"])
            if known is None or fits(known, equipment):
                continue
            pattern = NEAREST[known["pattern"]] if nearest else known["pattern"]
            choices = options(pattern, equipment, [row["name"] for row in out])
            if not choices:
                continue  # nothing fits yet; left for him to decide if nothing does
            same_kind = bool(item.get("weight_kg")) == bool(choices[0]["weight_kg"])  # bodyweight reps differ from loaded ones
            new = as_exercise(choices[0], item.get("sets"), item.get("reps") if same_kind else None,
                              item.get("rest_s") if same_kind else None)
            swaps[index] = f"{item['name']} → {new['name']}"
            out[index] = new
    return {**day, "exercises": out}, [swaps[index] for index in sorted(swaps)]


TEMPLATES = {
    "upper": ["push_h", "pull_v", "push_v", "pull_h"],
    "lower": ["squat", "hinge", "squat", "core"],
    "full_a": ["push_h", "squat", "pull_h", "glute", "core"],
    "full_b": ["lunge", "push_v", "hinge", "triceps"],
}


def build_day(template: str, equipment) -> list[dict]:
    out: list[dict] = []
    for pattern in TEMPLATES[template]:
        choices = options(pattern, equipment, skip=[item["name"] for item in out])
        if choices:
            out.append(as_exercise(choices[0]))
    return out


def library_json() -> list[dict]:
    return [{**item, "pattern_label": PATTERNS[item["pattern"]]} for item in LIBRARY]
