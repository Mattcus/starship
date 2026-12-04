# Starship — data model

How Starship 2.0's rooms, tracks and crew sit on top of the existing database (`backend/starship.db`, SQLModel). Everything here is **additive** (decision D5).

## 1. Shared fields

Every entity the app shows in a room gets these columns (added to existing tables with safe defaults, and built into new ones):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `room` | str | derived (see §4) | Which room it lives in: `bridge`, `navigation`, `studio`, `comms`, `shuttle`, `vault`, `gym`, `kitchen`, `wardrobe`, `quarters`, `rec`, `observatory`, `library` |
| `track` | str | `life` | `day_job`, `creative` or `life`. Drives the context engine (days off boost `creative`). |
| `tags` | str (comma list) | `""` | Free tags. (`Project.tags` already exists.) |
| `source` | str | `manual` | Where it came from: `manual`, `crew:<name>`, `import:<name>`, `calendar`, `health`, `rule:<id>` |
| `owner` | str | `marcus` | Whose record it is. Ready for a linked account later. |
| `sharing` | str | `private` | `private` or `shared:<person>`. Not used until the linked account exists. |

Add to: `project`, `projecttask`, `goal`, `commitment`, `nudge`, `memory`, `opportunity`, `contact`, `invoice`, `receivedincome`, `calendarevent`, `proposedblock`.

## 2. Existing tables → rooms

| Existing table (rows today) | Starship 2.0 home | Notes |
|---|---|---|
| `project` (7) | Studio (creative), Vault (day job) | Projects are already "quests" (main/side, nested via `parent_id`). `is_day_job=true` → `track=day_job`, `room=vault`. |
| `projecttask` (87) | Room of its project | Quest "missions". |
| `goal` (2) | Room by `area` | `area=career` → studio, money → vault, etc. Goals appear on the Bridge as highlights. |
| `commitment` (3) | Bridge | Today's commitments. |
| `calendarevent` (268), `calendarrole`, `eventrule`, `proposedblock`, `schedulesettings` | Navigation | iCloud CalDAV sync stays on the server. The phone also reads EventKit directly (Phase 1+). |
| `opportunity` (29), `opportunitycandidate` (239), `opportunitysource` (20) | Shuttle | The Scout's pipeline. |
| `contact` (0) | Comms / Quarters | Phone Contacts import later; edits stay in Starship. |
| `invoice`, `receivedincome`, `pastincome`, `financialprofile`, `credit` | Vault | Money tally, income streams, paid hours and commissions. |
| `crewmember` (3) | Crew | Gains `seat`, `home_room`, `roams`, `avatar_spec` (§3). |
| `chatthread`, `chatmessage` (126), `teamchatmessage` (94) | Crew chat / group chat | Unchanged. |
| `memory` (7) | Crew context | Unchanged. |
| `nudge` (315), `proactivereview` (166), `checkinfeedback` | Proactive system | Becomes the suggestion pipeline's delivery log. |
| `dailybriefing` (40), `weeklyreview` (5), `meeting` | Bridge / planning session | |
| `notificationsettings`, `pushsubscription` | Settings → per-room | Web push stays for the PWA; the app adds APNs (Phase 1). |
| `userprofile`, `claudeusage` | System | Claude caps keep working as-is. |

## 3. New tables

### `room`
| Field | Type | Notes |
|---|---|---|
| `key` | str, PK | `bridge`, `navigation`, … |
| `name` | str | Display name, editable |
| `position` | int | Carousel order. Bridge is home (position 0) and can't be switched off. |
| `state` | str | `on`, `dimmed`, `off` |
| `crew_seat` | str | e.g. `navigator`; null for Bridge |
| `crew_member_id` | int? | FK crewmember; null until the seat is filled |
| `theme` | json | Colours and art set for the diorama |
| `modules` | json | Ordered list of module ids shown inside the room, e.g. `["today","quests","habits"]` |
| `setup_status` | str | `not_started`, `in_progress`, `done`, for one-room-at-a-time setup |
| `glance` | json | Cached quick-glance line(s) for the carousel, written by rules |
| `updated_at` | datetime | |

Seeded with 13 rows in design-doc order. Seeding never overwrites a row that exists.

### `crewmember` additions
`seat` (str), `home_room` (str), `roams` (bool), `avatar_spec` (json, vector bust customiser settings), `avatar_upload` (str path, optional).

### `device`
For decision D6. `id`, `name` ("Marcus's iPhone"), `token_hash`, `created_at`, `last_seen_at`, `revoked` (bool). Only the hash is stored.

### `habit` (Phase 2+, shape now)
`id`, `room`, `title`, `cadence` (`daily`, `weekdays`, `x_per_week:3`…), `time_segment` (`morning`, `midday`, `evening`, `any`), `streak`, `best_streak`, `last_done_on`, plus the shared fields.

### `rule` (Phase 2+, shape now)
AI-written, code-run automation. `id`, `room`, `title`, `trigger` (json), `condition` (json), `action` (json), `enabled`, `written_by` (crew member), `approved_at`, `last_fired_at`, `why` (shown in "Why am I seeing this?").

### `person` (Quarters, Phase 3)
Family and friends, including child profiles: `id`, `name`, `relationship` (`child`, `partner`, `brother`, `parent`, `friend`…), `birthday`, `contact_id?`, `notes`, plus shared fields. Multiple children supported from day one.

## 4. Deriving `room` and `track` for existing rows

Run once as a migration (dry run first, prints counts, writes nothing):

- `project.is_day_job = true` → `track=day_job`, `room=vault`
- other `project` → `track=creative`, `room=studio`
- `projecttask` → copy from its project
- `opportunity*` → `room=shuttle`, `track=creative`
- `calendarevent` → `room=navigation`; `track` from its calendar role (`calendarrole`) where one maps, else `life`
- `invoice`, `receivedincome`, `pastincome` → `room=vault`; track from linked project, else `creative`
- `goal` → by `area`: `career`/`creative` → studio, `money`/`income` → vault, `health` → gym, `family` → quarters, `wellbeing` → observatory; else bridge
- everything else → `room=bridge`, `track=life`

## 5. Context engine inputs (reference)

- **Day type:** `work_office`, `work_home`, `day_off`, `holiday`, from calendar roles + schedule settings.
- **Time segment:** `early`, `morning`, `midday`, `afternoon`, `evening`, `late`, from local time (Australia/Melbourne).
- **Track weighting:** `day_off` boosts `creative`; work hours mute `creative` prompts except quick captures.
