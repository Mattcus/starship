# Phase 0 — Foundation: "the ship turns on"

**Goal:** Starship runs as a real app on Marcus's iPhone 17 Pro Max. He can spin the room carousel, open the Bridge with his real data, open any room, and it all still works on the train with no signal. No new features beyond that: Phase 0 proves the plumbing.

**Out of scope:** final diorama art, HealthKit, EventKit, notifications from the app (APNs), crew chat in the app, room setup flows, widgets. The web app still does those for now.

## Work items

### A. Repo and safety (Marcus + Claude Code)
1. Create the private GitHub repo `starship`; add it as `origin` to the existing git history and push `main`. Check that `.gitignore` keeps out `.env`, `.session-secret`, `*.db`, `backups/`, `archive/`.
2. Make a development clone (e.g. `~/Developer/starship`), separate from the live folder in Documents.
3. Add `CLAUDE.md`, `docs/decisions.md`, `docs/data-model.md`, `docs/phase-0.md` to the repo.

### B. Server: additive changes (branch `phase-0/server`)
4. Add the shared fields (`room`, `track`, `source`, `owner`, `sharing`, plus `tags` where missing) to the tables listed in data-model §1, as an Alembic migration `0017_rooms_and_tracks`.
5. Add the `room` and `device` tables and the `crewmember` additions. Seed the 13 rooms without overwriting anything.
6. Backfill `room`/`track` with the rules in data-model §4. Script supports `--dry-run`; run the dry run first on a preview snapshot and show Marcus the counts.
7. Device pairing: `POST /api/v2/devices/pair` (app password → token, rate-limited), `GET /api/v2/devices`, `DELETE /api/v2/devices/{id}`. Bearer-token dependency for all `/api/v2` routes.
8. Screen endpoints:
   - `GET /api/v2/carousel`: rooms in order with state, crew seat and member (name, colour, avatar), and a one-line glance + badge count each. Rules only, no AI.
   - `GET /api/v2/bridge`: reuse `today`/`now` logic (next action, free time, commitments, goal highlights, crew notes) in one response.
   - `GET /api/v2/rooms/{key}`: room info + its modules' data. For Phase 0 the modules are: Studio → quests + missions; Navigation → today's and tomorrow's events; Vault → money tally; Shuttle → top opportunities; every other room → an empty "set up this room" module.
   - `PATCH /api/v2/rooms/{key}`: rename, reorder (`position`), `state` on/dimmed/off.
   - `POST /api/v2/tasks/{id}/done`: tick a mission (the first write path, to prove offline queueing).
9. Tests for every new route, the migration (old rows keep their data; web app endpoints unchanged) and the backfill. All existing tests still pass.

### C. iPhone app (branch `phase-0/ios`)
10. Xcode project `ios/Starship.xcodeproj`, bundle id `com.flammington.starship`, iOS 26, SwiftUI, Marcus's team; installs on his phone from Xcode.
11. `Core/`: API client (async/await, Bearer token from Keychain, base URL = Tailscale address in release, preview server :8090 in debug), SwiftData cache, offline write queue, design tokens.
12. First launch: enter server address (prefilled) + app password → pair → token in Keychain. Then Face ID lock on every open (and after 5 minutes in the background).
13. **Carousel:** side-on rotating carousel of the rooms that are on (dimmed rooms shown faded); Bridge at home position. Swipe to rotate with momentum and snapping; each stop shows the room's placeholder diorama (3–4 parallax layers), name, crew bubble and glance line + badge. Tap to enter.
14. **Bridge screen:** next action, today's commitments, free time, goal highlights, crew notes, all from `/api/v2/bridge`.
15. **Room screen (shared template):** header with room name and crew bubble, then its modules as reorderable cards. Studio, Navigation, Vault and Shuttle show real data; others show "Set up this room — coming soon".
16. **Room management:** long-press carousel → edit mode: drag to reorder, switch a room on / dimmed / off. Saved to the server.
17. **Tick a mission** from the Studio room; works offline (queued, shows as done, syncs later).
18. Offline: every screen renders from cache with a small "Updated 08:12" stamp; a calm banner when the Mac can't be reached.

### D. Ship it
19. Merge both branches to `main` after checks pass; restart the live service; install the release build on Marcus's phone pointing at the live server.

## Acceptance checklist (Marcus ticks these on his phone)

- [ ] Starship opens on my iPhone from its own icon and asks for Face ID.
- [ ] I can spin the carousel smoothly and it snaps to each room; the Bridge is home.
- [ ] Each room shows its name, a crew bubble (or an empty seat), and a one-line glance.
- [ ] The Bridge shows my real next action and today's commitments, matching the web app.
- [ ] Studio shows my real quests and missions; Navigation shows today's calendar; Vault shows my money tally; Shuttle shows opportunities.
- [ ] I can reorder rooms and switch one off or dimmed, and it stays that way after closing the app.
- [ ] In flight mode the app still opens and shows what it last knew, with an "updated" time.
- [ ] I can tick a mission in flight mode; when I'm back online it's ticked in the web app too.
- [ ] The old web app and the Scriptable widget still work exactly as before.
- [ ] No data was lost: project, task, event and chat counts match the backup taken before the migration.
- [ ] I can see my iPhone in the paired devices list and revoke it.

## Definition of done
All boxes ticked, all tests green, `main` pushed to GitHub, decisions log updated with anything decided along the way.
