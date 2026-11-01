"""Merge the legacy Telegram assistant's structured records into Starship.

Reads only data/ship.db and agents.py from the supplied archive. It never
executes the archived application or reads archived environment files.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlmodel import Session, select

from app.db import engine, init_db
from app.models import CrewMember, Memory, Project


DB_MEMBER = "FlammingtonShip/data/ship.db"
AGENTS_MEMBER = "FlammingtonShip/agents.py"


def parsed_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def category_for(name: str) -> str:
    value = name.casefold()
    if any(term in value for term in ("career", "acting", "headshot")):
        return "Career"
    if any(term in value for term in ("aspect", "client", "visual")):
        return "Client work"
    if any(term in value for term in ("jetlance", "reverie", "game", "software")):
        return "Digital"
    if any(term in value for term in ("film", "screen", "sketch", "girl", "eternity", "heart", "bone", "bravado", "georgy")):
        return "Creative"
    return "General"


def parse_crew(source: str) -> list[dict]:
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "TEAM" for t in node.targets):
            team = ast.literal_eval(node.value)
            return list(team.values())
    return []


def legacy_notes(row: sqlite3.Row, tasks: list[sqlite3.Row], decisions: list[sqlite3.Row]) -> str:
    sections: list[str] = []
    fields = (
        ("Objective", row["objective"]),
        ("Definition of done", row["definition_of_done"]),
        ("Current phase", row["current_phase"]),
        ("Next action", row["next_action"]),
        ("Blockers", row["blockers"]),
        ("Original deadline", row["deadline"] if row["deadline"] and not _iso_date(row["deadline"]) else None),
        ("Previous notes", row["notes"]),
    )
    sections.extend(f"{label}: {value.strip()}" for label, value in fields if value and value.strip())
    if tasks:
        task_lines = []
        for task in tasks:
            detail = f" — {task['description']}" if task["description"] else ""
            if task["notes"]:
                detail += f" ({task['notes']})"
            task_lines.append(f"- [{task['status']}] {task['title']}{detail}")
        sections.append("Legacy tasks:\n" + "\n".join(task_lines))
    if decisions:
        decision_lines = []
        for decision in decisions:
            line = decision["summary"]
            if decision["rationale"]:
                line += f" — Rationale: {decision['rationale']}"
            decision_lines.append(f"- {line}")
        sections.append("Legacy decisions:\n" + "\n".join(decision_lines))
    return "\n\n".join(sections)


def _iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def do_import(archive_path: Path, skip_backup: bool = False) -> dict:
    with zipfile.ZipFile(archive_path) as archive:
        source_db = archive.read(DB_MEMBER)
        crew_defs = parse_crew(archive.read(AGENTS_MEMBER).decode("utf-8"))
    source_hash = hashlib.sha256(source_db).hexdigest()

    db_path = Path(engine.url.database or "flammington.db")
    if not db_path.is_absolute():
        db_path = Path.cwd() / db_path
    if db_path.exists() and not skip_backup:
        backup_path = db_path.with_name(f"{db_path.stem}.pre-legacy-import-{datetime.now().strftime('%Y%m%d-%H%M%S')}{db_path.suffix}")
        with sqlite3.connect(db_path) as live, sqlite3.connect(backup_path) as backup:
            live.backup(backup)
        print(f"Database backup: {backup_path}")

    with tempfile.NamedTemporaryFile(suffix=".db") as source_file:
        source_file.write(source_db)
        source_file.flush()
        old = sqlite3.connect(source_file.name)
        old.row_factory = sqlite3.Row
        old_projects = old.execute("SELECT * FROM projects ORDER BY id").fetchall()
        old_tasks = old.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        old_memories = old.execute("SELECT * FROM memories ORDER BY id").fetchall()
        old_decisions = old.execute("SELECT * FROM decisions ORDER BY id").fetchall()
        tasks_by_project: dict[int, list[sqlite3.Row]] = {}
        decisions_by_project: dict[int, list[sqlite3.Row]] = {}
        for task in old_tasks:
            if task["project_id"] is not None:
                tasks_by_project.setdefault(task["project_id"], []).append(task)
        for decision in old_decisions:
            if decision["project_id"] is not None:
                decisions_by_project.setdefault(decision["project_id"], []).append(decision)

        init_db()
        counts = {"projects_added": 0, "projects_kept": 0, "crew_added": 0, "crew_kept": 0, "memories_added": 0, "memories_kept": 0}
        with Session(engine) as session:
            project_map: dict[int, int] = {}
            for row in old_projects:
                existing = session.exec(select(Project).where(Project.title == row["name"])).first()
                deadline = date.fromisoformat(row["deadline"]) if _iso_date(row["deadline"]) else None
                description_parts = [part.strip() for part in (row["description"], row["objective"]) if part and part.strip()]
                description = "\n\n".join(dict.fromkeys(description_parts))
                notes = legacy_notes(row, tasks_by_project.get(row["id"], []), decisions_by_project.get(row["id"], []))
                if existing:
                    project = existing
                    counts["projects_kept"] += 1
                else:
                    status = row["status"] if row["status"] in {"idea", "active", "blocked", "paused", "done"} else "idea"
                    priority = row["priority"] if row["priority"] in {"low", "medium", "high"} else "medium"
                    project = Project(
                        title=row["name"][:160], description=description,
                        type="ongoing" if not row["definition_of_done"] and not deadline else "finite",
                        category=category_for(row["name"]), status=status, priority=priority,
                        deadline=deadline, cadence=f"{row['weekly_hours']:g} hours/week" if row["weekly_hours"] else "",
                        tags="legacy telegram import", notes=notes,
                    )
                    if parsed := parsed_datetime(row["created_at"]):
                        project.created_at = parsed
                    if parsed := parsed_datetime(row["updated_at"]):
                        project.updated_at = parsed
                    session.add(project)
                    session.flush()
                    counts["projects_added"] += 1
                if existing and not existing.notes and notes:
                    existing.notes = notes
                project_map[row["id"]] = project.id or 0

            existing_names = {member.name.casefold() for member in session.exec(select(CrewMember)).all()}
            for item in crew_defs:
                name = item["name"]
                if name.casefold() in existing_names:
                    counts["crew_kept"] += 1
                    continue
                session.add(CrewMember(
                    name=name,
                    role=item["title"],
                    personality=f"{item['personality']}\n\nInterject when: {item['interject_when']}",
                    description=item["role"],
                    avatar=item.get("emoji", ""),
                    backend="ollama", model_name="", active=True,
                    check_in_style="balanced", check_in_frequency="daily",
                    permissions="projects.read,projects.write",
                ))
                existing_names.add(name.casefold())
                counts["crew_added"] += 1

            existing_memory_keys = {memory.source_key for memory in session.exec(select(Memory).where(Memory.source_key.is_not(None))).all()}
            for row in old_memories:
                key = f"telegram-archive:{source_hash[:16]}:memory:{row['id']}"
                if key in existing_memory_keys:
                    counts["memories_kept"] += 1
                    continue
                project_id = project_map.get(row["project_id"]) if row["project_id"] is not None else None
                created = parsed_datetime(row["created_at"]) or datetime.now(timezone.utc)
                updated = parsed_datetime(row["updated_at"]) or created
                session.add(Memory(category=row["category"] or "context", content=row["content"], importance=max(1, min(3, int(row["importance"] or 2))), project_id=project_id, source_key=key, created_at=created, updated_at=updated))
                counts["memories_added"] += 1
            session.commit()
        old.close()
    counts["source_sha256"] = source_hash
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Path to FlammingtonShip archive zip")
    parser.add_argument("--skip-backup", action="store_true", help="Skip the automatic database backup")
    args = parser.parse_args()
    print(json.dumps(do_import(args.archive, args.skip_backup), indent=2))
