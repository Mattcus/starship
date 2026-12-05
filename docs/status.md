# Status and handoff

Where things stand, so any Claude session can pick up without the earlier chats. Update this at the end of each working session.

## 2026-12-05: handoff from Claude chat to Claude Code

**Done (in Claude chat):**
- Master design doc written with Marcus: `docs/design.md` (copy of the claude.ai doc as of 2026-12-04; the claude.ai version stays the live one Marcus edits).
- Existing Starship inspected: FastAPI + SQLModel + SQLite server, React PWA, running from `~/Documents/FLAMMINGTON STARSHIP` on the Mac mini via the menu bar service. Data in `backend/starship.db` with nightly backups in `backend/backups/`. Git history checked: no secrets ever committed.
- Repo pushed to GitHub (`Mattcus/starship`). Specs added: `CLAUDE.md`, `docs/decisions.md`, `docs/data-model.md`, `docs/phase-0.md`.
- Decisions made: extend the existing server (D2); crew seats confirmed (D9).

**Not started:** all of Phase 0 sections B (server) and C (iPhone app).

**Next:** Phase 0 section B on branch `phase-0/server`. Back up the database, show Marcus the room/track dry-run counts before applying, open a pull request. Then section C.

**Marcus's setup:**
- iPhone 17 Pro Max. Xcode and Claude Code installed on the Mac mini.
- Apple Developer Program: **not paid yet**. Use the free Personal Team for Phase 0: no push notifications, iCloud or TestFlight, and the app needs reinstalling from Xcode every 7 days. Pay before Phase 1 (APNs).
- Tailscale, Ollama (PC + Mac) and the Claude API key are already set up for the existing server.
- Development clone: `~/Developer/starship`. Live folder: `~/Documents/FLAMMINGTON STARSHIP`. Don't edit the live folder; it only pulls `main`.

**Working with Marcus:** plain English, short updates, no jargon dumps. He gets overwhelmed by noise: give him one clear next step at a time.
