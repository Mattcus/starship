# CLAUDE.md — Starship

Guide for any Claude (Claude Code on the Mac mini, or Claude in chat) working in this repo. Read this first, then `docs/status.md`, `docs/decisions.md` and the current phase spec in `docs/`. Anything that needs the paid Apple Developer account or the real iPhone goes on `docs/needs-paid-account.md` and waits for the end; don't build it in the meantime.

## What Starship is

Marcus's personal life-management app. A native iPhone app (SwiftUI) backed by the existing Starship server that runs on his Mac mini. The home screen is a side-on rotating carousel of rooms, each room drawn as a diorama, with an AI crew that lives in the rooms. Marcus is the captain; there is no AI captain.

Master design doc: `docs/design.md` (a copy of the "Flammington Life App — Master Design Doc" on claude.ai). Current state and next step: `docs/status.md`. When this file and the design doc disagree, the decisions log wins, then this file, then the design doc.

## Core principles (do not break these)

1. **Daily use never waits on AI.** Screens load from the database and plain rules. AI does setup, writes rules, and handles chat. Plain code runs the day.
2. **Nothing is lost.** All schema changes are additive. Never drop or rename a column or table holding Marcus's data. Back up `backend/starship.db` before any migration.
3. **The old app keeps working.** The existing React web app (PWA) and the Scriptable widget must keep working until Marcus says the iPhone app replaces them.
4. **Approval-gated changes.** The crew proposes; Marcus approves. Keep this for any crew-made change to projects, tasks, goals, money or the calendar.
5. **Quiet by default.** Every notification goes through the suggestion budget. When unsure, don't notify.
6. **Fun, not childish.** Big, bright, sleek. Light game layer focused on finishing goals.

## Repo layout

```
backend/     FastAPI + SQLModel + SQLite server (existing). Python 3.11+.
  app/       Server code. app/api/ = routes. models.py = tables.
  migrations/ Alembic. Server also adds missing columns on startup (db.add_missing_columns).
  tests/     pytest. Run before every commit.
  scripts/   service.sh (menu bar service), preview.sh (safe copy on :8090), seed.py
frontend/    Existing React/Vite PWA. Maintenance only.
ios/         NEW. Xcode project "Starship" (SwiftUI, iOS 26+). Phase 0 creates it.
docs/        Specs, decisions log, data model.
```

## Running things

- Live server: runs from the menu bar app on the Mac mini, port 8080, reached on the phone through Tailscale Serve. **Do not develop against it.**
- Development server: `backend/scripts/preview.sh` → port 8090 on a database snapshot, with scheduler, push, Claude calls and iCloud writes off. Point the iOS debug build at this.
- Tests: `cd backend && source .venv/bin/activate && pytest -q`.
- iOS: open `ios/Starship.xcodeproj`, scheme "Starship", run on Marcus's iPhone 17 Pro Max (team: Marcus's Personal Team for now; paid account before Phase 1).

## Git workflow

- `main` = what the live server runs. Work on feature branches (`phase-0/…`) in a **separate clone or worktree**, never in the live folder, so the running server is never half-edited.
- Small commits, plain-English messages that say what changed for Marcus ("Show the Bridge from today's data").
- Merge to `main` only when tests pass and the phase checklist item is ticked. Then restart the live service: `backend/scripts/service.sh restart`.
- Never commit `.env`, `.session-secret`, `*.db`, `backups/`, `archive/`, API keys or device tokens.

## API conventions for the iPhone app

- New endpoints for the app live under `/api/v2/…` in `backend/app/api/v2/`. Existing `/api/…` routes stay unchanged for the web app.
- Auth: `Authorization: Bearer <device token>` (see Phase 0). Cookie sessions stay for the web app.
- Responses are shaped for screens: one request per screen where possible (like `/api/today`).
- Money is integer cents. Times are ISO 8601 UTC; the app converts to Australia/Melbourne.
- Every new entity carries the shared fields: `room`, `track`, `tags`, `source`, `owner`, `sharing` (see `docs/data-model.md`).

## AI tiers (use the cheapest that works)

0. Rules engines (no AI) — default for everything daily.
1. On-device Apple Foundation Models (iPhone) — quick text tidy-ups, classification, offline.
2. Ollama on the home server (PC model first, Mac mini fallback) — background jobs.
3. Claude API — crew chat, setup and rule-writing. Respect the existing hard caps in `ai.py` (calls/day, calls/month, US$ monthly cap). Never raise caps without Marcus.

## Swift conventions

- SwiftUI + Observation (`@Observable`), SwiftData for the offline cache, async/await networking. No third-party packages without a decision log entry (Rive is pre-approved for room animation).
- One folder per feature: `Carousel/`, `Bridge/`, `Rooms/<Room>/`, `Crew/`, `Core/` (API client, cache, auth, design system).
- Design tokens live in `Core/Design/` — colours, type, spacing, corner radii. No hard-coded colours in views.
- Every screen must render from cache with no network (show a small "last updated" stamp).
- Anything drawn (rooms, furniture, decorations, crew look options, garment kinds, character icons): when it's added, removed or changed, update the asset list in `docs/art-assets.md` and the art export (`ios/StarshipTests/ArtExport.swift`) in the same change. Marcus may replace all the art with his own later.

## Things Marcus has decided (don't re-ask)

- No hands-free/voice-first mode (he types on the train).
- Day Job is an income stream in the Vault, not a room; it can be edited or removed.
- Day Job and Creative are separate tracks; days off boost creative prompts.
- Rooms can be switched off (dimmed or removed) and reordered. Settings live in the rooms.
- Designed for Marcus only for now; records are shaped so his wife can get a linked account later. One child profile today, but adding another must be possible.
