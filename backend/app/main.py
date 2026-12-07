"""Flammington Ship API."""
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session
from starlette.middleware.sessions import SessionMiddleware

from sqlmodel import Session

from . import quests, schedule
from .db import engine, init_db
from . import calendar_service, comms, crew_seats, gym, kitchen, library, observatory, quarters, rec, vault, wardrobe, opportunity_intelligence, rooms, runtime, scheduler, tools
from .api import v2 as api_v2
from .api import auth, calendar, career, chat, crew, execution, inbox, opportunities, progress, projects, quests as quest_routes, today, rhythm
# Re-exported for callers and tests that use these helpers through app.main.
from .api.common import _reply_text_after_user, _resolve_chat_calendar_action  # noqa: F401

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with Session(engine) as session:
        schedule.adopt_written_dates(session)
        quests.migrate(session)
        quests.ensure_day_job_quest(session)
    with Session(engine) as session:
        tools.sync_all_project_memories(session)
        tools.ensure_crew_colors(session)
        opportunity_intelligence.seed_profile(session)
        opportunity_intelligence.seed_sources(session)
        opportunity_intelligence.repair_sources(session)
    with Session(engine) as session:
        rooms.seed(session)  # adds missing rooms and crew seats; never overwrites
        comms.seed(session)  # the starting channels, once; never overwrites
        vault.seed(session)  # the starting income streams, once, with no amounts
        wardrobe.seed(session)  # opens the Wardrobe the first time
        observatory.seed(session)  # and the Observatory (Phase 4)
        kitchen.seed(session)  # and the Kitchen (Phase 4, slice D)
        gym.seed(session)  # and the Gym (Phase 4, slice F)
        quarters.seed(session)  # and the Quarters (Phase 5)
        rec.seed(session)  # and the Rec Room (Phase 5, slice G)
        library.seed(session)  # and the Library (Phase 5, slice H)
        crew_seats.fill(session)  # every room that is on has its crew member
    if not runtime.preview_mode():
        scheduler.start_scheduler()
    yield
    scheduler.stop_scheduler()


app = FastAPI(title="Flammington Ship", version="0.3.0", lifespan=lifespan)


def _session_secret() -> str:
    """Use SESSION_SECRET, or a private generated key when it is missing or a placeholder."""
    configured = os.getenv("SESSION_SECRET", "").strip()
    if configured and configured not in {"replace-with-a-random-secret", "local-dev-change-this"}:
        return configured
    # A publicly known signing key would let anyone forge a signed-in cookie.
    secret_file = Path(__file__).resolve().parents[1] / ".session-secret"
    try:
        stored = secret_file.read_text().strip()
        if len(stored) >= 32:
            return stored
    except FileNotFoundError:
        pass
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated)
    secret_file.chmod(0o600)
    log.warning("SESSION_SECRET is missing or a placeholder; generated a private key in %s", secret_file.name)
    return generated


app.add_middleware(SessionMiddleware, secret_key=_session_secret(), https_only=os.getenv("COOKIE_HTTPS_ONLY", "false").lower() == "true", same_site="lax")
for module in (auth, projects, execution, career, quest_routes, opportunities, calendar, crew, chat, inbox, progress, today, rhythm):
    app.include_router(module.router)
for v2_router in api_v2.routers:
    app.include_router(v2_router)
_login_failures = auth._login_failures


static_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
@app.get("/")
def root():
    index = static_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse("""
        <main style="font:16px system-ui;max-width:620px;margin:12vh auto;padding:24px;color:#26332b">
          <h1>Flammington Ship is running</h1>
          <p>The web app has not been built yet. In a second Terminal window, run:</p>
          <pre>cd "frontend" &amp;&amp; npm install &amp;&amp; npm run build</pre>
          <p>Then restart the backend and reload this page.</p>
        </main>
    """)

if static_dir.exists():
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        root = static_dir.resolve()
        target = (root / path).resolve()
        # Only serve files inside the built frontend; "../" segments must never
        # reach backend/.env, the database, or other project files.
        if path and target.is_relative_to(root) and target.is_file():
            return FileResponse(target)
        return FileResponse(root / "index.html")
