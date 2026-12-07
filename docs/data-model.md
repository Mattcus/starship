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

### `dayoverride` (Phase 1, slice A)
Marcus's one-tap word on what kind of day it is. `date_key` (YYYY-MM-DD, Melbourne; primary key), `day_type` (`day_off`, `low_energy`, `sick`, `family`, `deep_work`), `set_at`, `source` (`marcus`). It wins over the calendar for that date; deleting the row goes back to the calendar. `schedulesettings` also gains `commute_minutes` (default 45, each way on office days).

### `inboxitem` (Phase 1, slice B)
Quick capture. `id`, `text`, `status` (`open`, `done`, `filed`), `project_id?`, `task_id?` (set when it became a mission), `client_id` (the phone's id, so a resent offline capture is saved once), `created_at`, `updated_at`, plus the shared fields. Rules guess `room` from project names and plain words ("$84" → vault, "email" → comms); empty means the inbox.

### `suggestionfeedback` (Phase 1, slice B)
How Marcus answered a Bridge suggestion: `key`, `kind` (`mission`, `day_job`, `commitment`, `inbox`, `warning`), `response` (`done`, `later`, `skip`), `created_at`. The last 30 days lift kinds he does and sink kinds he skips.

### `chatmessage.client_id`, `teamchatmessage.client_id` (Phase 1, slice C)
New column, empty by default (migration 0020, additive). The phone's id for a message Marcus typed, so a message resent after a dropped connection is answered once, not twice.

### `projecttask.position`, `projecttask.client_id`, `missionstep.client_id` (Phase 1, slice E)
New columns (migration 0021, additive). `position` is Marcus's mission order within a project, 0 by default; lists sort by `position`, then creation, so untouched projects keep their old order. `client_id` is the phone's id for a mission or step added offline, so a resend is saved once.

### `crewmember.avatar_spec` (Phase 1, slice G)
Existing column, now used. JSON object of option keys: `skin`, `face`, `hair`, `hair_color`, `eyes`, `brows`, `eyewear`, `facial_hair`, `headwear`, `collar`, `collar_color`, `background`. The phone owns the list of options; the ship checks only the shape. Empty (`{}`) means "not built yet"; the phone then draws a steady default from the member's id.

### `habit`, `habitcheck`, `routine`, `routinerun` (Phase 1, slice F)
New tables (migration 0022, additive; each made only if missing).
- `habit`: `id`, `room`, `title`, `cadence` (`daily`, `weekdays`, `x_per_week:1`–`7`), `time_segment` (`morning`, `midday`, `evening`, `wind_down`, `any`), `streak`, `best_streak`, `last_done_on`, `active` (false = put away), `position`, `client_id`, plus the shared fields.
- `habitcheck`: one row per habit per day done (`habit_id`, `done_on`). Unticking deletes the row; streaks are worked out from these rows.
- `routine`: like `habit`, plus `steps` (json text: `[{title, minutes}]`). Defaults to `morning`.
- `routinerun`: one row per routine per day run (`routine_id`, `done_on`, `minutes`).

### `opportunity.client_id` (Phase 2, slice A)
The phone's id for an opportunity Marcus adds himself, so a resent offline add is saved once (migration 0023). Empty for everything else. The phone shows the design's stage names over the existing `pipeline_stage` values without changing them: Found = `new`, Shortlisted = `interested`, Drafting = `drafting`, Sent = `applied`, Follow-up = `follow_up`; Won / Lost / Parked come from `closed` with its `closed_reason` (`won`; `rejected`, `no_reply`, `withdrawn`; `not_available`), and anything else closed shows as Closed. See `backend/app/shuttle.py`.

### `contact.client_id` (Phase 2, slice B)
The phone's id for a contact it adds, so a resent offline add is saved once (migration 0024). People brought in from Apple Contacts use `apple:<Apple's id>`, so picking the same person again doesn't make a second row, and get `source = import:apple`. "In touch today" sets `last_contacted` and moves `relationship_status` from `new` to `in_touch`. Linking a contact to an opportunity sets `opportunity.contact_id` and fills the opportunity's organisation if it was empty. See `backend/app/contacts.py`.

### `credit.client_id` (Phase 2, slice C)
The phone's id for a past credit added offline, so a resend is saved once (migration 0025). `use_in_pitches = false` hides a credit from drafts without deleting it. Drafts stay in `opportunity.pitch_draft` and `cover_letter_draft`; the bio library is the existing `userprofile` row. See `backend/app/bio.py`.

### The Scout (Phase 2, slice D)
No new columns. The Scout is a `crewmember` row with `seat = scout` and `home_room = shuttle`, and `room.crew_member_id` for `shuttle` points at it. Ranking reads `opportunity.score_dimensions` (`financial` ≥ 4 counts as anchor income), then `opportunity_fit_score` (or `fit_score` × 20), then `estimated_effort_hours`. Parking by chat uses the existing close (`closed_reason = not_available`, `revisit_on`). See `backend/app/scout.py`.

### `contentchannel`, `contentpost` (Phase 2, slice E)
Comms (migration 0026). `contentchannel`: `name`, `kind` (social / video / blog / newsletter / other), `side` (personal / business), `link`, `cadence` ("" / daily / three_weekly / twice_weekly / weekly / fortnightly / monthly), `status` (active / paused / removed; removed hides, never deletes), `position`, `client_id`, plus the shared fields. `contentpost`: `title`, `notes`, `caption`, `status` (idea / drafting / ready / posted / dismissed), `side`, `channel_id` (null while an idea), `group_id` (links copies of one idea across channels), `planned_on`, `posted_on`, `post_url`, `origin` (typed, project:<id>, mission:<id>, inbox:<id>, crew:<name>), `client_id`, plus the shared fields. See `backend/app/comms.py`.

### `incomestream`, plus stream links on `invoice` and `receivedincome` (Phase 2, slice F)
Vault (migration 0027). `incomestream`: `name`, `kind` (salary / hourly / commission / other), `track` (day_job / creative), `expected_monthly_cents` (null = not set yet), `rate_cents`, `project_id`, `note`, `status` (active / paused / removed; removed hides, never deletes), `position`, `client_id`, plus the shared fields. New nullable columns: `invoice.stream_id`, `invoice.client_id`, `invoice.chased_on`, `receivedincome.stream_id`, `receivedincome.client_id`, `financialprofile.tax_set_aside_percent`. Because `invoice.project_id` and `receivedincome.project_id` are required, a stream with no project gets a hidden "holder" project (status archived, room vault, tag `income-stream`, source `rule:income_stream`) that is renamed with its stream and kept out of Studio and the project pickers. Day Job salary is not logged as payments; the Vault uses its expected monthly amount. See `backend/app/vault.py`.

### `worklog`, pay columns, `invoice.kind`, savings and freedom (Phase 2, slice G)
Paid work (migration 0028). `worklog`: `project_id`, `task_id` (optional), `started_at`, `ended_at` (null while the timer runs), `minutes`, `worked_on` (Melbourne date), `rate_cents` (snapshot of the hourly rate when stopped, so a later rate change never rewrites what's owed; null when not hourly), `note`, `invoice_id` (set once on an invoice draft; cancelling the draft frees it), `client_id`, plus `tags` and `source`. New columns: `project.paid_kind` / `projecttask.paid_kind` ("" not paid, hourly, fixed, commission; missions can't be commission, and "" on a mission means "as the project"), `rate_cents`, `fee_cents`, `stream_id` (plain id, no foreign key; never the Day Job stream) on both; `invoice.kind` ("" / hours / milestone); `financialprofile.savings_cents` and `financialprofile.freedom_hits` (JSON: milestone percent → first date reached, kept even if the target changes). See `backend/app/paid_work.py`.

### `wardrobeitem` (Phase 3, slice A)
The closet (migration 0029). `name`, `photo` (file name under `media/wardrobe/`, "" if none), `layer` (top / bottom / one_piece / outer / shoes / accessory, "" = not sorted yet), `category` (a kind within the layer, see `CATEGORIES` in `backend/app/wardrobe.py`), `colours` and `seasons` (JSON lists), `warmth` / `formality` / `comfort` (1–5, null = not set), `rain_ok`, `favourite`, `status` (available / wash / lent / repair / removed; removed hides, never deletes), `tag_state` (needs_tags / suggested / confirmed), `notes`, `client_id`, `created_at`, `updated_at`, plus the shared fields (`room` = wardrobe). Photos live on disk, not in the database; `backups.backup_media()` copies new ones to `backups/media/`.

### `wardrobeitem.ai_attempts`, `ai_source`, `ai_tried_at` (Phase 3, slice B)
Migration 0030. How many times the Stylist has tried to tag the piece from its photo (stops at 3), which model suggested the tags (`claude` or `ollama:<model>`, "" if none), and when it last tried. Claude calls are recorded in `claudeusage` with reason `wardrobe tagging`.

### `weathercache` (Phase 3, slice C)
Migration 0031. One row per Melbourne forecast day (`forecast_date`, YYYY-MM-DD), replaced by newer fetches: `source` (open-meteo), `summary` (JSON: label, symbol, high, low, rain_chance, rain_mm, wind_kmh, feels_morning, feels_evening, coldest_out, warmest_out, rain_out), `hourly` (JSON list of hours: time, temp, feels, rain_chance, wind, code), `fetched_at`. Not Marcus's data; safe to refetch. See `backend/app/weather.py`.

### `wearlog` (Phase 3, slice D)
Migration 0032. What Marcus wore on a day: `worn_on` (YYYY-MM-DD), `item_ids` (JSON list), `outfit_id?`, `source` (`pick`, `custom`, `saved`), `client_id` (so a queued write isn't counted twice), `created_at`. The outfit engine ranks recently worn pieces lower. Written by "Wearing this" (slice E). Every tap adds a row (resends with the same `client_id` don't); if he logs twice in a day, the last one is what he wore.

### `stylerule` (Phase 3, slice D)
Migration 0032. One row per changed style rule (unchanged rules use their defaults in `outfits.RULES`): `key` (unique), `value` (JSON), `set_by` (`marcus` or the crew member whose approved proposal set it), `why`, `updated_at`.

### `dress_level` on `eventrule` and `calendarrole` (Phase 3, slice D)
Migration 0032. `casual`, `smart_casual`, `smart`, `formal` or empty. On `eventrule` it applies to every event with that title; on `calendarrole` to the whole calendar. See D19.

### `outfit` (Phase 3, slice E)
Migration 0033. An outfit Marcus saved and named: `name`, `item_ids` (JSON list of `wardrobeitem` ids), `archived` (removing hides it; never deleted), `client_id`, `created_at`, `updated_at`, plus the shared fields (`room` "wardrobe", `track`, `owner`, `sharing`, `tags`, `source`). Offered first by the outfit engine on days it fits (every piece ready, no warnings, close to the best pick).

### `wishlistitem` (Phase 3, slice F)
Migration 0034. A piece Marcus wants: `name`, `link` (http/https only, or empty), `note`, `gap_key` (the gap it fills, empty if none), `status` (`wanted`, `got` or `removed`; never deleted), `client_id`, `created_at`, `updated_at`, plus the shared fields (`room` "wardrobe", `track`, `owner`, `sharing`, `tags`, `source`). No prices. Gaps themselves aren't stored: `wardrobe_gaps.py` works them out from the closet each time. "Not now" on a gap writes a `checklisthold` row keyed `wardrobe-gap:<key>` that hides it for 180 days.

### `wardrobeitem.look` (Phase 3 extra: the drawn figure)
Migration 0035. JSON of how the piece is drawn on Marcus's figure in Try it on, only where it differs from the usual look for its kind: `sleeves` (none/short/long), `neck` (crew/v/collar/hood/turtle/lapel), `fit` (slim/regular/loose), `length` (short/regular/long), `pattern` (plain/stripes/check/print), and `shade` (an exact colour, `#RRGGBB`). Default `{}`. The usual looks are `_KIND_LOOK` in `backend/app/wardrobe.py`; the API sends both the full look (`look`) and his own choices (`look_own`). The Stylist suggests a look when it tags a new photo.

### `calmperiod` (Phase 4, slice A)
Migration 0036. A stretch of calm mode: `kind` (`hour`, `tonight` or `day`), `started_at`, `until` (UTC), `ended_at` (set by "End now" or when a new choice replaces it; empty while running), `client_id`. Rows are never deleted. Calm is on when a row has no `ended_at` and `until` is in the future (`observatory.is_calm`).

### `checkin` (Phase 4, slice A)
Migration 0036. A mood and energy check: `mood` and `energy` (1–5 each), `note`, `client_id`, `created_at`, plus the shared fields (`room` "observatory", `track`, `owner`, `sharing`, `tags`, `source`).

### `logentry` (Phase 4, slice B)
Migration 0037. A captain's log entry: `text` (up to 4,000 characters), `day` (the Melbourne date it's about), `archived` (removing hides it; never deleted), `client_id`, `created_at`, `updated_at`, plus the shared fields (`room` "observatory").

### `win` (Phase 4, slice B)
Migration 0037. A win Marcus added himself: `title`, `day`, `archived`, `client_id`, `created_at`, plus the shared fields. Automatic wins aren't stored: `captains_log.collect` reads them each time from finished missions and quests, `receivedincome`, `financialprofile.freedom_hits`, `routinerun`, `habitcheck` (3+ in a week) and `wearlog` (saved outfits).

### `observatorysettings` (Phase 4, slice B)
Migration 0037. One row: `winddown_time` ("HH:MM" Melbourne, empty = off), `winddown_routine_id`, `log_prompt` (show the evening question), `log_prompt_hidden_on` ("Not today").

### `healthday` (Phase 4, slice C)
Migration 0038. One daily total from Apple Health: `day` (Melbourne date), `kind` (`sleep_minutes`, `resting_hr`, `active_kj`, `steps`, `weight_kg`, `dietary_kj`, `workout_minutes`, `workouts`, `workout_kj` (slice D)), `value`, `source` ("health" or "sample"), `updated_at`. One row per day and kind; a new reading replaces the old, except sample rows never replace real ones. Values outside sensible ranges are refused.

### `energyprofile` (Phase 4, slice D)
Migration 0039. One row: `height_cm`, `weight_kg` (used when Apple Health has no weight), `birth_year`, `body` (male/female, for the formula), `activity` (sitting, light, on_feet, physical), `override_kj` (his own base budget), `evening_check`.

### `food` (Phase 4, slice D)
Migration 0039. A food he used or made, values per 100 g: `name`, `brand`, `code` (Open Food Facts barcode; one row per barcode), `kj_100g`, `protein_100g`, `carbs_100g`, `fat_100g`, `serving_g`, `serving_label`, `favourite`, `archived`, `last_used_at`, plus the shared fields (`room` "kitchen", `source` own/off).

### `meallog` (Phase 4, slice D)
Migration 0039. One thing eaten: `day`, `meal` (breakfast, lunch, dinner, snack), `name`, `food_id` or `recipe_id`, `grams`, and the totals `kj`, `protein_g`, `carbs_g`, `fat_g` (stored, so editing a food never rewrites history), `status` (logged, or suggested for photo guesses in slice E), `archived`, `client_id`, plus the shared fields (`source` phone/quick/meal/photo).

### `recipe` (Phase 4, slice D)
Migration 0039. A saved meal or recipe: `name`, `items` (JSON list of foods with grams and totals), `serves`, `method`, `archived`. Slice E plans dinners from these.

`meallog` gained (migration 0040, slice E): `photo` (file in `media/kitchen/`), `ai_state` (reading, waiting, ready, failed), `ai_items` (JSON [{name, grams}] the Cook saw), `ai_source`, `ai_attempts`. A photo row stays `status` suggested until he accepts it.

### `mealplan` (Phase 4, slice E)
Migration 0040. A planned dinner: `day`, `meal` (dinner for now), `recipe_id`, `serves`, `archived`, `created_at`, `updated_at`, plus the shared fields. Clearing a day hides the row.

### `groceryitem` (Phase 4, slice E)
Migration 0040. A line on the Kitchen's list: `name`, `key` (lower-case name, how plan lines match), `amount` (text, e.g. "450 g"), `grams`, `from_plan` (rebuilt from the dinners) or his own, `ticked`, `archived`, `client_id`, plus the shared fields (`source` phone/plan).

### `trainingplan` (Phase 4, slice F)
Migration 0041. The Gym's plan: `name`, `goal`, `days_per_week`, `place` (gym/home), `equipment` (JSON), `injuries`, `days` (JSON list: key, name, kind strength/run, minutes, outdoor, distance_km, exercises [{name, sets, reps, weight_kg, step_kg, rest_s}]), `status` (active/archived, only one active), `written_by` (you or a crew member), `created_at`, `updated_at`, plus the shared fields.

### `workout` (Phase 4, slice F)
Migration 0041. One session: `day`, `plan_id`, `day_key`, `name`, `kind` (strength/run), `status` (done/skipped), `shortened`, `started_at`, `finished_at`, `minutes`, `kj` (estimate), `note`, `archived` (Remove hides it), `client_id` (a resend changes nothing), `created_at`, plus the shared fields.

### `workoutset` (Phase 4, slice F)
Migration 0041. A set in a workout: `workout_id`, `exercise`, `set_no`, `target_reps`, `reps`, `weight_kg`, `done`. The next-weight rule reads these.

### `bodymeasure` (Phase 4, slice G)
Migration 0042. A tape measurement or weigh-in for the build tracker: `day`, `kind` (weight kg; waist, neck, hips, chest, arm, thigh cm), `value`, `note`, `archived` (Remove hides it), `client_id`, `created_at`, plus the shared fields. The scale and the body-fat guess are worked out from these each time, never stored.

### `gymplace` (Phase 4, plan editor)
Migration 0043. Somewhere Marcus trains: `key` (made on the phone so it works offline; "gym" and "home" to begin with), `name`, `kind` (gym or home), `equipment` (JSON list of `gym_library.EQUIPMENT` keys), `today` (the date he picked it for today only), `archived` (Remove hides it), `created_at`, `updated_at`, plus the shared fields. `trainingplan.place` now holds a place key, and each day in `trainingplan.days` may carry its own `place`. Editing the plan in the app changes the active row in place (so the rotation carries on) and keeps a copy of the old version as an archived row tagged "version".

### `adminitem` (Phase 5, slice A)
Migration 0044. Life admin in the Quarters: `kind` (renewal, appointment, enrolment, document), `title`, `person` (who or what it's for), `due` (optional for a document), `due_time` (HH:MM, appointments), `warn_days` (how far ahead it joins the pressing list), `repeat_months` (0 = once), `place` (where an appointment is), `kept_at` (where a document is kept), `cost_cents`, `notes`, `status` (open or done), `done_on`, `archived` (Remove hides it), `client_id`, `created_at`, `updated_at`, plus the shared fields.

### Quarters home tables (Phase 5, slice B)
Migration 0045. All carry `client_id`, `created_at`, `updated_at` and the shared fields.
- `homejob`: `title`, `every_days`, `next_due`, `last_done`, `warn_days`, `evening_before` (shows on the Bridge from 4 pm the day before), `notes`, `archived`.
- `homeproject`: `title`, `steps` (JSON list of `{text, done}`), `budget_cents`, `notes`, `status` (open or done), `archived`.
- `wishitem`: `title`, `for_person` (`home` now; `wife` in slice D), `price_cents`, `link`, `notes`, `goal_id` (the Vault savings goal, once made), `status` (wanted, got, removed).
- `warranty`: `item`, `bought_at`, `bought_on`, `ends_on`, `link` (manual or receipt), `notes`, `archived`.
- `shoppingitem`: house shopping lines: `name`, `amount`, `ticked`, `archived`. The Kitchen's grocery lines stay in their own table.

`goal.tracks` gained `workouts_week` (slice G): current value = workouts done this Monday-to-Sunday week.

The Kitchen gauge now says where "burnt" came from (`burnt_from`: health or gym).

Rest blocks are ordinary `proposedblock` rows with `tags` "rest" and `source` "rule:rest".

### `rule` (Phase 2+, shape now)
AI-written, code-run automation. `id`, `room`, `title`, `trigger` (json), `condition` (json), `action` (json), `enabled`, `written_by` (crew member), `approved_at`, `last_fired_at`, `why` (shown in "Why am I seeing this?").

### Quarters people tables (Phase 5, slice C)
Migration 0046. All carry `client_id`, `created_at`, `updated_at` and the shared fields.
- `person`: `name`, `circle` (family, friend; partner and child in slices D and E), `relationship` ("Brother"), `catchup_days` (0 = no rhythm), `last_in_touch`, `contact_id` (optional Phase 2 contact), `notes`, `archived`. More than one child is just more rows.
- `keydate`: `person_id` (optional), `kind` (birthday, anniversary, other), `title` (own name; a birthday uses the person's), `month`, `day`, `year` (optional), `warn_days` (default 14), `done_year` (the year it was marked sorted), `notes`, `archived`.
- `giftidea`: `person_id`, `text`, `price_cents`, `link`, `status` (idea, bought, given, removed).
- `gathering`: `title`, `on`, `at_time`, `place`, `people` (JSON person ids), `guests` (JSON `[{name, bringing}]`), `notes`, `status` (planned, done, cancelled), `archived`.

### Quarters: his wife (Phase 5, slice D)
Migration 0047.
- `person` gains `datenight_days` and `break_days` (0 = no rhythm; only used for circle `partner`).
- `activityidea`: `client_id`, `for_whom` (date, kids), `text`, `setting` (indoor, outdoor, either), `cost` (0 free to 3), `notes`, `last_used`, `archived`, plus the shared fields.
- A date night is a `gathering` with `tags` "datenight" and her id in `people`. Booked date nights and break days are `proposedblock` rows with `tags` "datenight" or "breakday" and `source` "rule:datenight" or "rule:breakday".

### Quarters: kids (Phase 5, slice E)
Migration 0048.
- `person` gains `school` and `school_info` (used for circle `child`).
- `milestone`: `client_id`, `person_id`, `title`, `on`, `notes`, `archived`, plus timestamps, `tags` and `source`.
- A kid's routine is a `routine` with `tags` "child-<person id>" and `room` "quarters". Their appointments and enrolments are `adminitem` rows whose `person` matches their name (case-insensitive). Kids' activity ideas are `activityidea` rows with `for_whom` "kids".

### Quarters: trips (Phase 5, slice F)
Migration 0049.
- `trip`: `client_id`, `title`, `place`, `starts`, `ends`, `budget_cents`, `goal_id` (the Vault savings goal, made on his tap), `climate` (hot, warm, mild, cold or ""), `wet`, `near_home`, `notes`, `status` (planning, done, cancelled), `archived`, plus timestamps and the shared fields.
- `tripitem`: `client_id`, `trip_id` (none = his usual packing list), `kind` (booking, packing, itinerary), `title`, `done`, `on`, `at_time`, `end_time`, `place`, `cost_cents`, `ref`, `notes`, `sort`, `block_id` (the itinerary's ghost block), `archived`, plus timestamps and the shared fields.
- Itinerary ghost blocks are `proposedblock` rows with `tags` "trip" and `source` "rule:trip".

### Rec Room (Phase 5, slice G)
Migration 0050.
- `recitem`: `client_id`, `kind` (show, film, game, book, podcast), `title`, `status` (want, playing, done, dropped), `minutes` (a sitting), `episodes` (a season), `season`, `episode`, `percent`, `chapter`, `effort` (easy, focused), `rating` (1–5), `genres` (JSON: names he typed, or `{id, name}` from TMDB/RAWG), `people` (JSON, unused yet), `year`, `external` ("tmdb:movie:603", "tmdb:tv:1396", "rawg:3498"), `started_on`, `finished_on`, `notes`, `sort`, `archived`, plus timestamps and the shared fields.
- `releasewatch`: what the tracker found. `external` (a season is "tmdb:tv:<id>:s<n>"), `kind`, `title`, `shelf` (coming, like), `release_on`, `reason`, `genres`, `year`, `minutes`, `state` (new, added, not_for_me), `checked_at`, plus timestamps and the shared fields; `source` "rule:releases".

### Library (Phase 5, slice H)
Migration 0051.
- `skill`: `client_id`, `title`, `area`, `why`, `level` (0–10, worked out from the steps), `minutes_week` (target, default 60), `card_id` (Iris's waiting approval card), `notes`, `sort`, `archived`, plus timestamps and the shared fields.
- `skilllevel`: one checklist step. `client_id`, `skill_id`, `level` (1–10), `title`, `done`, `done_on`, `sort`, `archived`, plus timestamps and the shared fields; `source` "phone" or "crew:Iris".
- `practicelog`: `client_id`, `skill_id`, `on` (date), `minutes`, `note`, `archived`, plus timestamps and the shared fields. Navigation blocks tagged `skill-<id>` also count once approved and finished.
- `learnitem`: `client_id`, `skill_id` (optional), `kind` (course, book, tutorial, video), `title`, `link`, `status` (want, doing, done), `percent`, `notes`, `sort`, `archived`, plus timestamps and the shared fields.

### Rewards (Phase 5, slice I)
Migration 0052.
- `trophy`: `key` (the rule and the thing, e.g. "quest:12", "habit:3:30", "workouts:50"; never awarded twice), `kind` (trophy, badge), `tier` (bronze, silver, gold), `title`, `detail`, `earned_on`, `seen`, `unlock_key`, `archived`, plus timestamps and the shared fields; `source` "rule:rewards"; `room` is where it was earned.
- `unlock`: `key` ("decor:plant", "avatar:headwear:crown"), `kind` (decor, avatar), `part` and `option` (for crew looks, matching the phone's avatar parts), `label`, `trophy_id`, `earned_on`, `archived`, plus timestamps and the shared fields; a decoration's `room` is where it stands ("" when put away).
- `treat`: `client_id`, `title`, `for_kind` (quest, goal, other), `for_id`, `for_title`, `cost_cents`, `status` (waiting, earned, had), `earned_on`, `had_on`, `archived`, plus timestamps and the shared fields.
- `rewardsettings`: one row, `treats_on` (off by default).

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

## 5. Context engine (built in Phase 1 slice A: `backend/app/day_context.py`, `GET /api/v2/context`)

- **Day type:** `office`, `wfh`, `show`, `day_off`, `family`, `deep_work`, `low_energy`, `sick`. A `dayoverride` row wins. Otherwise, from the calendar: a "sick" event → `sick`; a show, rehearsal or fixed show date on a project → `show`; a day-job shift (calendar role `day_job`) with no "off work" marker → `office` (or `wfh` when every shift title starts "WFH"); a family occasion on a personal calendar (birthday, party, Christmas…, or three hours or more) → `family`; anything else → `day_off`.
- **Segments:** `sleep`, `morning`, `commute`, `work`, `lunch`, `after_work` on working days; `sleep`, `morning`, `day`, `evening` otherwise; then `wind_down` (the hour before quiet hours) and `sleep`. Wake and sleep come from quiet hours; commute from `schedulesettings.commute_minutes` (none when working from home); lunch is 12:30–1:30 inside a long shift.
- **Tracks:** `day_job`, `creative`, `life`, each `off`, `low`, `on` or `boost`. The day job is only on in work hours. Creative is boosted on days off, deep-work days and show days. Family days and a family event happening now boost life over anything flexible. Sick and low-energy days quieten creative work. Quiet hours turn everything off.
