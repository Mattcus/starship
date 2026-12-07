# Starship — decisions log

Newest at the bottom. Each entry: what we decided, why, and what it rules out. Change a decision by adding a new entry that supersedes it, never by editing an old one.

---

### D1 — 2026-12-04 · Name
The app is **Starship**. "Flammington Ship" / "STARSHIP — Flammington Studios" are earlier names for the same system.

### D2 — 2026-12-04 · Extend the existing server, don't replace it
The iPhone app talks to the existing Starship server (FastAPI + SQLite on the Mac mini). New features are added alongside existing ones.
**Why:** it already has the crew, AI routing with Claude spending caps, iCloud calendar sync, push, approvals, backups, Tailscale access and ~33 commits of tested behaviour, plus all of Marcus's real data (7 projects, 87 tasks, 268 calendar events, 315 nudges, chat history).
**Rules out:** a fresh server and data import.

### D3 — 2026-12-04 · Native SwiftUI iPhone app
iOS 26+, built for iPhone 17 Pro Max first. Mac app and watchOS companion later. The React PWA stays as-is (maintenance only) until the iPhone app replaces it.
**Why:** HealthKit, EventKit, widgets, Live Activities, App Intents, Focus filters and Apple Foundation Models all need native.

### D4 — 2026-12-04 · One repo on GitHub
The existing `FLAMMINGTON STARSHIP` git history becomes the `starship` private repo on GitHub, with a new `ios/` folder. Development happens in a separate clone; the live folder only ever runs `main`.

### D5 — 2026-12-04 · Additive schema only
New columns get defaults or are nullable; new tables are new. Existing tables and columns are never dropped or renamed while the web app depends on them. Back up the database before every migration (the existing nightly backups stay on).

### D6 — 2026-12-04 · Device token auth for the iPhone app
The app pairs once (Marcus enters the app password on the phone), gets a long-lived device token stored in the Keychain, and sends it as a Bearer header. Tokens can be revoked from Settings. Face ID unlocks the app locally.
**Why:** native cookie sessions are fragile; the widget already uses a separate key successfully.

### D7 — 2026-12-04 · Offline-first reads
The app caches every screen's last response in SwiftData and always renders from cache first, then refreshes. Writes made offline are queued and sent when the server is reachable. Conflicts: server wins for crew-made changes, phone wins for Marcus's own edits made later.

### D8 — 2026-12-04 · Rooms are data, not code
The 13 rooms, their order, on/off state, crew assignment and module layout are stored in a `room` table on the server, so they can be reordered, switched off and customised without an app update.

### D9 — 2026-12-04 · Existing crew carries over
Eleanor, Clara and Maya keep their names, personalities and chat history. Seats (confirmed by Marcus 2026-12-04):
- Eleanor (execution & project planning) → **Project Lead**, Studio
- Clara (publicity & marketing) → **Comms Officer**, Comms
- Maya (wellbeing, capacity, career alignment) → **Wellbeing Officer**, Observatory (roams)
The other crew seats start empty and are filled during each room's setup. (Superseded by D16: seats in rooms that are on fill themselves.)

### D10 — 2026-12-04 · Phase 0 diorama art is placeholder
Phase 0 uses simple layered placeholder dioramas (flat shapes + parallax) so the carousel mechanics can be tested. Final 2.5D art and Rive animation come in a later phase.

### D11 — 2026-12-05 · Phase 0 server details (proposed in the `phase-0/server` pull request)
- **Starting room states:** Bridge, Navigation, Studio, Shuttle and Vault start **on** (they have real data in Phase 0). The other eight start **dimmed**, so they show faded on the carousel until each is set up. Marcus can change any of them from the phone.
- **Empty room = not placed yet.** New records get `room = ""` and are placed by the data-model §4 rules when read. The backfill only fills empty rooms and never moves a record that already has one.
- **Goal areas `financial`/`finance` → Vault**, alongside `money`/`income` (Marcus's income goal uses `financial`).
- **Shared fields** go on the twelve tables listed in data-model §1. `projecttask.source` already existed (default `user`) and is left as it is; calendar events default to `source = calendar`.
- **Pairing without a server password** is refused, except in the private preview (port 8090), so the debug build can pair there.
- **Revoking a device** marks it revoked rather than deleting it, so the list keeps a record.

### D12 — 2026-12-06 · The Telegram system is retired
The old Telegram crew is not part of Starship any more. Don't plan around it, move anything from it, or keep it as a channel. The Scout starts fresh in the Shuttle. This overrides the Telegram mentions in `docs/design.md` (sections 2, 9, 11 and 12).

### D13 — 2026-12-06 · Vault income streams
Income streams are their own table, editable on the phone; they start with no amounts, and Marcus fills them in. Payments and invoices still need a project, so a stream without one gets a hidden holder project. Day Job salary isn't logged payment by payment: the Vault uses the monthly amount Marcus sets, so the existing income tallies stay about outside income. The tax set-aside is a percentage of outside income since 1 July (Australian financial year).

### D14 — 2026-12-06 · Paid work and freedom milestones
Paid hours are logged in a `worklog` table, not on missions, so time can be invoiced, edited and freed again; the mission's logged minutes still count up. The hourly rate is copied onto each log when it stops. Invoice drafts come from plain rules (unbilled hours older than 14 days, milestones due within 3 days) and Marcus sends every invoice himself. Freedom = outside income averaged over the last three full months, against the replacement target in the financial profile; each 25/50/75/100% milestone records the first date it was reached and the phone celebrates it once. On the Bridge, the Freedom card replaces the monthly-income goal when a target is set. The running timer lives on the phone, so it works with no signal.

### D15 — 2026-12-06 · The Scout is the Opportunities Officer; paid-account work waits for one list
- The Shuttle's crew seat is shown as **Opportunities Officer**, a job title like the rest of the crew (Comms Officer, Wellbeing Officer). Marcus still picks their own name. Only the words he sees changed: the stored seat key stays `scout`, and the API paths and code names stay as they are. A crew member brought aboard with the old default role "Scout" takes the new title; a role Marcus wrote himself is never changed. This overrides "Scout" in `docs/design.md`.
- Everything that needs the paid Apple Developer account or the real iPhone (every slice H, installing, push, Live Activities, the share sheet, Reminders sync, and the acceptance checks on the phone) is kept in `docs/needs-paid-account.md` and done all together at the end. New items like that go on that list instead of being built.


### D16 — 2026-12-06 · Every room's crew member works the same way
- **Automatic:** every room that is switched on has its crew member. An empty seat is filled with that seat's default name, job title and brief (Navigator Nova, Opportunities Officer Juno, Quartermaster Quinn, Coach Rafe, Cook Remy, Stylist Sasha, Steward Hugo, Rec Officer Kit, Librarian Iris; Eleanor, Clara and Maya keep their seats). Switching a room on brings its member aboard. Dimmed and switched-off rooms wait. Rules only, in `backend/app/crew_seats.py`; never overwrites a name, role or look Marcus has set. This replaces "the other crew seats start empty" (D9) and the "Choose your Opportunities Officer" step (D15).
- **Same presentation:** in every room the member's bubble floats in the bottom corner with their name; tap it for their chat. The chat has a **Customise** button for name and look. Everyone aboard is on the Crew screen.
- **Extras on top:** a member can add room-specific features (the Opportunities Officer's weekly picks in the Shuttle), but these sit alongside the shared structure, not instead of it.

### D17 — 2026-12-06 · Clothes photos live on disk; the Wardrobe opens itself
- **Photos:** each clothes photo is shrunk on the phone (longest side 1200 px, JPEG) and stored as its own file under the server's media folder (`backend/media/wardrobe/`, set by `STARSHIP_MEDIA_DIR`), named at random. The database keeps only the file name. A changed photo gets a new file; the old one is kept (nothing is lost). Files are served only to a paired device. The nightly backup copies new photo files to `backups/media/` alongside the database copies. `backend/media/` is never committed.
- **Opening:** the first start with Phase 3 code switches the Wardrobe on (it was waiting for setup) and seats Sasha, the same way Comms opened. If Marcus has switched it off, it stays off.

### D18 — 2026-12-06 · How the Stylist's photo tagging shares the Claude caps
- Tagging is one call per piece, in the background, home model first when it can read photos. Claude calls count against the same daily, monthly and US$ caps (unchanged).
- Tagging stops when only 10 of the day's Claude calls are left, so crew chat always has some, and tags at most 20 pieces a day (`WARDROBE_TAGGING_DAILY_MAX`). A big first closet upload is spread over a few days; Marcus can tag by hand any time.
- Suggestions only fill empty fields with words from the Wardrobe's fixed lists, and need Marcus's Accept (or his own edit) before the outfit engine uses them.


### D19 — 2026-12-07 · How outfits are picked, and who sets the rules
- **Rules only:** the outfit pick is plain code on the ship (`backend/app/outfits.py`), from accepted, ready-to-wear pieces, the weather, the day type and the dressiest event. No AI, so it's there every morning even with Claude off.
- **Style rules:** eight settings (office and other-day dressiness, layer-up temperature, rain threshold, resting worn pieces, comfort first, colour lean, favourites). Marcus changes them in "How Sasha picks". Sasha can only propose a change in chat (`suggest_style_rule`), which waits for Marcus's approval like every other crew change.
- **Dress level lives on titles and calendars, not on event rows:** calendar sync replaces an event's row when it moves, so a level set on the row would be lost. It is stored on `eventrule` by title (like the rest of the event rules) and on `calendarrole` for a whole calendar. An event's own level wins over its calendar's.

### D20 — 2026-12-07 · The outfit figure is drawn from shapes, not AI pictures
- Try it on shows a plain dressmaker's mannequin (no face or hair, Marcus's choice) wearing the outfit, drawn on the phone from a fixed shape per kind of piece (tee, hoodie, chinos, boots…), tinted with the piece's colours. No AI drawing per piece: it's instant, works offline, looks consistent and costs nothing.
- Each piece has a small optional `look` (sleeves, neckline, fit, length, pattern, exact colour). Empty means the usual for its kind. The Stylist fills it in when it tags a new photo (inside the same call, so no extra Claude use); Marcus can change it in the piece sheet. Pieces tagged before this keep the usual look until edited.
- The photo squares stay alongside the figure everywhere outfits are shown.

### D21 — 2026-12-07 · How calm mode quiets the crew
- **Same gate as quiet hours:** the scheduler treats calm like quiet hours for anything the crew starts (follow-ups, rhythm messages, crew moments, crew pushes). Marcus's own reminders, routines and calendar alerts are not crew and still come.
- **Lengths in Melbourne time:** an hour from now; tonight until 7 am; all day until midnight. One calm at a time: a new choice ends the running one and starts fresh. Ending early keeps the row with `ended_at`.
- **Few things wait:** the crew don't write new follow-ups or rhythm messages during calm, so little piles up. The odd crew nudge already made is held and sent with the next round after calm ends, still inside the daily budget.

### D22 — 2026-12-07 · The week's load and rest are plain rules; rest protects time
- **Load:** each day scores its day type (office/show 3, home 2.5, deep work 2, family 1), plus hours of calendar time outside the day job, plus missions due (0.75 each), invoices due and waiting ghost blocks (0.5 each). Under 3 is light, 6 or more is heavy. A confirmed rest day reads "rest". Calm colours only.
- **What could give:** only missions that aren't booked dates, moved to the lightest later day in the week; and ghost blocks. Marcus's own taps act at once; the Wellbeing Officer can only propose (approval cards, as everywhere).
- **Rest blocks** are ghost blocks tagged `rest`. Confirming one writes it to his calendar like any block, but skips the "is this time free?" check, because rest protects time rather than booking it; clashes are listed on the block instead. A confirmed rest block quiets the crew exactly like calm mode (D21) and ends by itself.
- **Wind-down** is Marcus's own reminder, so calm and rest don't hold it back; quiet hours and the daily limit still do.

### D23 — 2026-12-07 · How Apple Health reaches the ship
- **Read only, daily totals only:** sleep (minutes, counted toward the morning it ends, Watch and phone overlap counted once), resting heart rate (the day's average), active energy and food energy (kJ), steps, weight (the day's last reading), workout minutes and count. Raw samples never leave the phone. Nothing is written to Health yet (that's slice I).
- **When:** once he taps "Connect Apple Health" in Settings, the phone sends the last 14 days, then the last 3 days each time the app opens (at most every 30 minutes), through the same offline queue as every other change.
- **Sample data** (simulator only, debug builds) is marked `source` "sample", never overwrites real Health rows, and can be cleared in one tap.
- **Entitlement:** HealthKit is switched on for simulator builds only, because the free Personal Team can't sign it for the phone. The phone build gets it with the paid account (paid list, Phase 4 item 24).
- **Plain rules use it:** under 6 hours' sleep is a "short night" (Observatory note now; the Gym planner goes easier in slice F).

### D24 — 2026-12-07 · How the Kitchen's energy gauge works
- **Base budget:** Mifflin-St Jeor from height, weight (Apple Health's latest, else the number he typed), age and body, times an ordinary day without workouts (mostly sitting 1.2, some walking 1.375, on my feet a lot 1.55, physical work 1.725), in kJ. His own number replaces it if he sets one. Until either is set, 8,700 kJ (Australia's reference adult) shows as a "starting budget".
- **The max** is the base plus what he burnt in workouts today (Apple Health's workout energy; logged Gym workouts join in slice F). Ordinary walking isn't added again, because the activity level already covers it.
- **Eaten** is his Kitchen log, or Apple Health's food energy if that's more (so Lifesum keeps working alongside). Never both added together.
- **Macro rings:** protein 1.6 g per kg, fat 30% of the max, carbs the rest. Information only.
- **Tone:** no red, no warnings. Plain words for what's left ("Room for about a snack"); going over shows a soft second lap and "Tomorrow's a fresh start."
- **Food search** goes through the ship to Open Food Facts (au first, no key, the app names itself; no personal details sent). A food is only stored on the ship once he uses it. If search can't be reached, his own, recent and favourite foods, saved meals and quick add all still work offline.
- **The Cook's evening check** is off until he turns it on, and it's crew, so calm mode and quiet hours hold it back.

### D25 — 2026-12-07 · Meal photos and the dinner plan
- **A meal photo is saved at once as a suggestion that doesn't count.** The Cook reads it in the background, the same way the Stylist tags clothes (D18): the home model first if it reads photos, else one Claude call inside the existing caps, never the last 10 of the day's calls (crew chat keeps them) and at most `KITCHEN_PHOTO_DAILY_MAX` (10) a day. Caps reached: it says "Waiting for the Cook" and is tried again every 15 minutes for two days. "Log it myself" is always there. Nothing is ever logged without his tap.
- **One guess for the whole plate** (name, foods with grams, total kJ and macros). Numbers out of range are refused. He fixes it with a portion slider (a quarter to three times) or types his own kJ (the macros follow it), and can rename it.
- **Dinners are planned from saved meals**, one a day, for the next 7 days, with serves. The grocery list is plain rules: each dinner's foods scaled by serves, added up by name, from today on. A line he ticked stays ticked when amounts change; lines no dinner needs any more are hidden. His own lines stay until he clears them. Clearing hides, never deletes.
- The Kitchen keeps its own list for now; sharing it with the Quarters' shopping is Phase 5.

### D26 — 2026-12-07 · How the Gym picks and sizes today's workout
- **One active plan.** Marcus can start a simple plan himself (gym or home, 2–4 days: upper, lower, and an easy run). The coach writes a fuller one in chat as an approval card (`propose_training_plan`); approving it archives the old plan, never deletes it.
- **Which day:** the plan's days in turn, after the last one he finished (skips don't move it on).
- **Fit to the day, plain rules:** sick → rest. Week target already met → rest. A short night (under 6 hours), a low-energy day type, or a check-in with energy 2 or less → shorten (about 70% of the time, one set fewer). Otherwise go. He can always "Start anyway".
- **When:** the first free window long enough today from the calendar. For an outdoor run, the driest one; 60% chance of rain or more says so.
- **Next weight (progressive overload):** every rep of every set two sessions running → up one step (2.5 kg, 2 kg dumbbells, 5 kg leg press). Missed reps two sessions running → down one step. Otherwise the same. If he lifts a different weight, the rule follows what he actually lifted. Bodyweight moves never change. Each suggestion says why in one line.
- **Logging:** a workout runs on the phone (kept across launches) with a rest timer per exercise and goes to the ship once, at the end, with a client id so a resend changes nothing. It needs at least one ticked set (runs need none).
- **Energy:** a rough MET estimate (strength 5, running 9 × body weight × hours). The Kitchen's "burnt" uses Apple Health's workout energy or the Gym's estimate, whichever is more, never both.

### D27 — 2026-12-07 · How the build tracker places him on the scale
- **Inputs, all his own:** tape (waist, neck, hips, chest, arm, thigh), weigh-ins (the Gym's, or Apple Health's; the Gym's wins on the same day, and a fresh one becomes the Kitchen's typed weight), height and formula (shared with the Kitchen's energy profile), logged lifts and workouts. No photos.
- **The guess, labelled as one:** body fat by the US Navy tape method (waist, neck, height; hips too for the female formula), lean mass = weight × (1 − body fat), and a lean-mass index (FFMI) normalised to 1.8 m. Strength is the best estimated one-rep max (Epley, capped at 12 reps) of each key barbell lift (bench, squat, deadlift, overhead press) in the last 8 weeks, against body weight. Dumbbell, incline and Romanian versions don't count as key lifts.
- **The scale (0–100):** average at 33, athletic at 66, muscular at 100. Anchors: FFMI 18 / 20.5 / 23 (women 14.5 / 16.5 / 19); lifts against body weight, bench 0.75 / 1.0 / 1.5, squat 1.0 / 1.5 / 2.0, deadlift 1.25 / 1.75 / 2.5, press 0.5 / 0.7 / 1.0 (women 65% of these). Consistency (workouts in 4 weeks against the plan) tops out at 80 on its own. Score = lean 45%, strength 40%, consistency 15%, over whichever parts have numbers.
- **A trend, not a judgement:** the score at the end of each of the last 12 weeks. The words compare now with 4 weeks ago: up or down by 2 or more is "building" or "dipped a little"; otherwise "holding steady". No daily verdicts, no red.
- **Workouts are wins** in the captain's log ("Trained: Upper body"). **The Health goal** is his own tap in the Gym: "Train N times a week" (area wellbeing, tracking `workouts_week`), filled in by this week's workouts and following the plan's days per week.


### D28 — 2026-12-07 · How the Watch and the phone share a workout
- **One workout, two screens.** The Watch app shows the plan's next workout ("Next up") once the phone has opened the Gym, and runs it: the current set with weight and reps (± to change), Done to tick, the rest timer with a tap on the wrist when it's time to go again, and Finish. Runs get a simple timer. The phone can carry on the same workout at any point.
- **Plain WatchConnectivity, no server.** The phone sends its copy as application context (the newest only); the Watch sends each change as a message if the phone is awake, else queued. Every change carries a time; the newer copy wins. A workout the phone has finished or cancelled is never brought back by a late message from the Watch.
- **Only the phone talks to the ship.** Finish on the Watch hands the workout to the phone, which logs it the usual way (queued with no signal, one client id, so a resend changes nothing).
- **Shared code** lives in `ios/Shared/` (the workout, its formatting and the wire format), in both targets.
- **Not on the wrist yet.** The Watch app isn't embedded in the phone app, and there's no HealthKit workout session (heart rate, kJ burnt) until the paid account (slice I).

### D29 — 2026-12-07 · Editing the training plan in the app
- **His own edits act straight away**, no card: name, days a week (1–7), where, each day's exercises (add, remove, reorder, sets, reps, starting weight, rest), add or remove days and runs. The coach can still write a whole plan in chat, as an approval card (D26).
- **Places and equipment.** He keeps a list of places (a gym and home to begin with) and ticks what each has, from nine kinds of kit. A plan has a place, and a day can have its own.
- **Plain-rule swaps, no AI.** A built-in library of about 40 exercises, each with a movement pattern and the kit it needs. An exercise a place can't do is swapped for the first one in the same pattern that fits, or the nearest pattern (squat ↔ single leg, pull down ↔ row, and so on) if those are used up. His sets carry over; reps and rest follow the new move when it switches between loaded and bodyweight. Exercises not in the library are left alone.
- **When swaps happen:** when he saves the plan, when he changes a place's kit (the plan follows), and for "Today at Home", which fits only today's workout and leaves the plan as it is.
- **Nothing is lost.** An edit keeps the old version as an archived plan. The rotation carries on from the same day. Weight progress follows each exercise by name, so a swap back picks up where it left off.
- **Starter plans** now go from 1 to 6 days and are built from the place's kit: upper/lower at a gym from two days, full body otherwise.

### D44 — 2026-12-08 · Reduce Motion and larger text
- **Reduce Motion** (the phone's setting): the carousel doesn't spin. It stays still under your finger and snaps to the next room when you let go, one room per swipe; tapping a side room jumps straight to it. The freedom milestone celebration fades in instead of popping and bouncing. The breathing circle stays one size and brightens and dims with the breath.
- **Larger text:** reading text (titles, headings, body, captions, badges) follows the phone's text size. At the standard setting nothing changes. It grows up to the second accessibility size (about twice standard); past that the side-by-side rows stop working, so it stops there. The home screen stops a little earlier (the largest non-accessibility size) because the building is drawn to fit one screen. Text drawn into the dioramas, the room names under the building and the date stay fixed.
- The pairing screen now scrolls and wraps at large sizes (it cut words off before).

### D43 — 2026-12-08 · Bank statements into the Vault
- **Import a CSV from Files** (Vault › Spending › Import). CommBank and ANZ (no header) and any statement with a header row (NAB, Westpac, ING, Up and others, with one amount column or separate debit and credit columns) are recognised. Anything else asks which column is the date, the description and the amount. The ship reads the file and shows what's new, what's already in and the categories; **nothing is saved until Save**.
- **Never doubled up:** each line's fingerprint is its date, amount, description and which repeat it is in that file, so two identical coffees on one day are both kept and re-importing the same or an overlapping statement skips lines already in.
- **Spending by category for the month**, money out only, transfers left out, with earlier and later months. Categories come from a short starter list (Groceries, Eating out, Transport, Fuel, Bills…); money in is Income. **Correcting a line teaches the rule** for that merchant ("Always put … in"); "Just this once" doesn't. A hand-set line is never moved by a rule. Corrections work offline (queued).
- Money is integer cents. No bank logins, ever. Up to 2 MB or 5,000 lines per file. Plain rules, no AI.
- Server: new tables `banktransaction`, `spendrule`, `bankimport` (migration 0055); `POST /api/v2/vault/bank/preview`, `POST /api/v2/vault/bank/import`, `GET /api/v2/vault/spending?month=`, `PUT /api/v2/vault/bank/transactions/{id}/category`.
- **Also fixed:** the app's folder wasn't shown in Files at all (`UIFileSharingEnabled` was missing), so the phone backups from D39 weren't reachable in Files › On My iPhone › Starship. They are now.

### D42 — 2026-12-08 · App-wide Settings: AI spending, ship status, notifications, export
- **AI spending** (read only): Claude calls today and this month, US$ spent against the monthly cap, and when it resets (the 1st). A warning shows from 80% of any cap. The caps stay in the Mac's `.env`; there's no route to change them.
- **Ship status:** online or offline, and when the ship last answered (kept on the phone, so it shows offline too).
- **Notifications:** on/off, the daily budget (1–20) and quiet hours, editable; saved through the offline queue. Same settings the server already used for every nudge.
- **Export everything:** every table as one JSON file, shared from the phone. Left out: push subscriptions, device token hashes, the push and widget keys, published calendar addresses, any column that looks like a token, password, secret or key, and query strings in web addresses. Needs the ship in reach.
- Server: `GET /api/v2/settings`, `PUT /api/v2/settings/notifications`, `GET /api/v2/export`. No schema change.

### D41 — 2026-12-08 · Evening wrap and Sunday planning
- **Evening wrap** on the Bridge from 7 pm: what got done today (from the captain's log, plus habits kept, six shown and the rest counted), tomorrow (day type, first event that isn't the day job, a reminder or a routine, and the top mission), and the wind-down line from his day segments. A card, never a notification. "Not tonight" hides it until tomorrow.
- **Sunday planning** with Nova (the Navigator), five steps: look back (last 7 days' wins, what slipped, energy 1–5), focus (one or two active goals), blocks (the week's suggested blocks: accept, move, skip, or suggest some), coming up (events, deadlines, birthdays, bills, unpaid invoices, the Scout's picks; mid-week it starts from today), and lock in. Offered as a big card on Sundays (for the week ahead); any other day it's a small row on the Bridge that opens this week's plan. All plain rules, no AI.
- **Focus goals score higher on the Bridge** all week: missions in a focus goal's quest get +20 (times the day's weight) and the reason "this week's focus: …". Warnings are never boosted.
- Server: new table `weekplan` (migration 0054); `GET/PUT /api/v2/week-plan`, `POST /api/v2/week-plan/{monday}/lock`, `POST /api/v2/evening/hide`. The Bridge payload gains `evening` and `week_plan`.

### D40 — 2026-12-08 · "Why am I seeing this?" and "Not relevant"
- **Every top-three row carries a reason**, built by plain rules from what scored it: the day type and its boost, the kind (hero quest step, next mission, day job, commitment, inbox), a due date, and how he's answered that kind before ("you usually do these", "you've passed on a few like this"). Hidden until he taps the small info button or long-presses.
- **Not relevant** joins Done / Later / Skip. It holds that row for a week and counts as a skip for scoring. Three on the same kind on the same kind of day (office, work from home, day off…) quietens that kind on that kind of day only.
- **Settings › Quietened on the Bridge** lists what's been quietened, with "Bring back". Bringing one back starts its count again. Warnings (like "needs more time than you have") have no "Not relevant": they stay.
- Server: `suggestionfeedback.day_type`, new table `suggestionmute` (migration 0053); `GET /api/v2/suggestions/quietened`, `DELETE /api/v2/suggestions/quietened/{key}`.

### D39 — 2026-12-08 · Backups off the Mac mini, and on the phone

- **Nightly, as before** (3 am): a snapshot on the Mac, the latest 14 kept. Each snapshot is checked (`PRAGMA integrity_check`) before it's copied anywhere.
- **Off the Mac:** compressed into `iCloud Drive/Starship Backups/` when iCloud Drive is on, and into any folder or drive named in `STARSHIP_BACKUP_COPIES` (":"-separated). Off the Mac it keeps the latest 14 nights plus the last of each month for a year. Photos are copied once and never removed. A drive that isn't plugged in shows as "not connected", not as a failure. The preview copy never writes off the Mac. Not encrypted by Starship: iCloud's own encryption applies (end-to-end with Advanced Data Protection).
- **On the phone:** the newest snapshot, compressed, in Files › On My iPhone › Starship › Ship backups, with the latest three kept and file protection on. The phone checks at most once a day when it opens (a status call) and downloads only a newer snapshot. "Save a copy now" makes a fresh snapshot and fetches it. "Send the newest copy" shares it (AirDrop to a Mac).
- **Settings › Backups** shows each place and when it last worked; a copy older than two days is marked.
- **Restore** is `backend/scripts/restore.sh` on the Mac: it lists every backup (Mac, iCloud, drives) or takes a file from the phone, checks it, asks for "yes", keeps the current database as `backups/before-restore-…`, and restarts. Nothing is deleted.

### D38 — 2026-12-07 · Goal rewards
- **Plain rules award everything, once.** A trophy for each finished quest (gold for a main quest, silver for a side quest) and each achieved goal (gold); a skill reaching level 5 (silver) and 10 (gold); outside income reaching 25, 50, 75 and 100% of the freedom target. Badges for a habit or routine's best streak reaching 7, 30 and 100 in a row, and for 10, 50, 100 and 250 workouts and 10 and 50 Rec Room finishes. Each says what it was for and the day it was earned, and stays even if the thing is undone. Checked when the Bridge or the trophy room opens and every 3 hours (7 am–10 pm). Existing finished quests and goals count from day one.
- **The trophy room** opens from a trophy button on the Bridge, with a count of new ones. No notifications.
- **Every trophy or badge unlocks the next piece** from one fixed list, decorations and crew looks taking turns: plant, captain's hat, lamp, silver top, rug, star shades, trophy stand, gold background, globe, crown, beanbag, flight jacket, fish tank, silver hair, neon sign, space helmet. New pieces only ever go on the end.
- **Decorations** are placed in any room from the trophy room (two per room: front left and back right, clear of the crew member) or put away. They're drawn into the room's diorama on the carousel.
- **Crew looks** appear in every crew member's look editor once unlocked; locked ones show with a padlock. Trophy looks are never picked by Randomise.
- **Real treats are optional and off by default.** He sets his own: a treat, what earns it (a quest, a goal, or something he names) and roughly what it costs. It's marked earned when the quest is done or the goal achieved; he marks "earned" or "had" himself otherwise. The Vault check is plain: this month's creative income, less the tax set-aside and treats already had this month, is what's spare. Nothing is bought for him.
- **No AI.**

### D37 — 2026-12-07 · The Library
- **Skills he adds himself**, each with an area, an optional "why", and a weekly practice target (60 min by default). Levels 0 ("Starting out") to 10.
- **Levels come from the checklist, never a guess.** A skill's level is the highest level whose steps are all ticked. Ticking or unticking a step (or adding one) works it out again.
- **Iris writes the checklist** when he taps "Ask Iris": one model call in the background (inside the Claude caps, falling back to the local model), 2–4 short, concrete steps for each of the 10 levels, posted as an approval card in her chat. Nothing changes until he approves. Approving keeps his own steps and anything already ticked, and replaces Iris's unticked ones. He can add, edit and remove steps himself at any time. One card waits at a time.
- **Practice** is logged by hand (minutes, a note), plus finished Navigation blocks tagged with the skill. The week runs from Monday. "Find a time" puts a 30-minute ghost block ("Practise X") in a free slot in the next 7 days; once a day (6:20 am) the skill furthest behind its target pro rata gets one offered, never more than one waiting per skill.
- **Learning list:** courses, books, tutorials and videos, optionally tied to a skill, want / doing / done with percent through.
- **Iris** can see the skills, levels and practice in chat.

### D36 — 2026-12-07 · The Rec Room
- **One list for everything:** shows, films, games, books and podcasts, each up next, now playing, finished or given up. Progress is the season and episode, a chapter, or percent through. Each has a sitting length (his, or a default per kind) and is easy or needs focus.
- **"Watched it"** moves a show or podcast on one episode, into the next season after the last episode he gave. The phone works out the next episode and sends the whole record, so a retry from the offline queue can't skip one.
- **"I've got N minutes"** (20 min to 2 hours) is plain rules: now playing first, then up next in his order; a sitting has to fit (books and podcasts fit any stretch). With today's check-in energy at 2 or less, or after 9 pm, things that need focus are left out ("Keeping it easy tonight").
- **The release tracker** uses TMDB (films, shows) and RAWG (games) with keys Marcus makes himself and puts in `.env` (`TMDB_API_KEY`, which may be a v4 read token, and `RAWG_API_KEY`). Without them the room says what's missing and everything else works. Once a day (6:15 am) and on "Check now": link list items by title (and year), then look for a new season of his shows, new films and games in the genres he likes, and existing ones like what he rated 4 or 5. Only titles, ids, dates and genre ids are sent. What he likes is a genre score from his own list (rated 4–5 counts 2, 3 or no rating 1, 1–2 counts −1, playing 1). People (cast, creators) are not used yet.
- **Shelves:** "Coming up" (by date) and "You might like", 8 each. Add to list puts it up next (a new season adds the show he already has); "Not for me" is remembered. Nothing already on his list is offered.
- **No AI.** The crew can see the lists and shelves in chat.

### D35 — 2026-12-07 · The Quarters: trips
- **A trip is kept like a goal:** a name, where, dates and a budget. "Save for it" makes a Vault savings goal (target = budget, due the day he leaves); changing the budget moves the goal. The goal stays if the trip is removed (it's money).
- **Bookings** start as a checklist (flights, stay, getting around, activities, travel insurance); he can add his own with a cost and a reference. In the 30 days before he leaves, what's still to book joins Pressing, gently (never overdue).
- **Packing:** "Add my usual list" adds a built-in list until he saves his own with "Make this my usual list". In the last two days, "Pack for …" joins Pressing.
- **The Stylist's pick** for the trip uses the climate he picks (hot, warm, mild, cold, likely rain). A trip marked close to home uses the home forecast once it's in range. Nothing about the destination is sent to any outside service. "Pack these" adds the pieces to the packing list.
- **Itinerary:** items with a day and a time become ghost blocks in Navigation (tagged `trip`) that he confirms. Changing an item moves a block that's still waiting; a confirmed block is his. Removing the item or the trip takes away waiting blocks only.
- **No AI.** Plain rules; Hugo can see upcoming trips and what's left to book in chat.

### D34 — 2026-12-07 · The Quarters: kids
- **A child is a `person` with circle `child`.** One today; "Add another child" is just another row. Their profile holds kinder or school (name and notes), their birthday (age shows in months under two) and no catch-up rhythm.
- **Routines are ordinary routines.** A kid's routine is a Phase 1 `routine` tagged `child-<id>` in room `quarters`, so it runs on the Bridge like any other and Done works in both places. Removing the child switches their routines off; nothing is deleted.
- **Milestones** are their own small table (what, when, notes), newest first, with "2 years ago" style wording.
- **Appointments and enrolments** are Life admin items whose "for" is the child's name (any case). Adding one from the kid's card fills that in, so there is one list, not two.
- **Things to do with the kids** use the shared idea list (`for_whom` kids) and the same weather rules as date nights. The day is the next day off (weekend, or a day marked not working) in the next eight days with two free hours between 9 and 5; today counts until 3 pm. "We did it" moves an idea to the back.
- **No AI.** Plain rules; Hugo can see the kids' names, ages and routines in chat.

### D33 — 2026-12-07 · The Quarters: his wife
- **One of her.** She is a `person` with circle `partner`; there is only ever one (adding her again updates the same row). She has her own chip (her name) instead of sitting in Family or Friends, and no catch-up rhythm.
- **Date nights on a rhythm** (weekly to monthly, fortnightly by default). A date night is a get-together tagged `datenight` with her in it. When it's been longer than the rhythm and none is planned, "Plan a date night" joins Pressing, gently (never overdue). "We had one tonight" logs one and restarts the clock.
- **The next free evening:** the first evening in the next ten days with nothing in the calendar or Navigation from 6 to 10 pm, Fridays and Saturdays first; tonight counts until 5 pm. Its forecast shows when there is one.
- **Ideas fit the weather.** A shared `activityidea` list (date ideas now, the kids' activities in slice E): inside, outside or either, and a rough cost. On a wet (50%+ rain) or cold (under 14°) evening, outside ideas are left out; on a fine one they come first. The least recently used come first, and booking one moves it to the back.
- **Booking** makes a planned date night and a ghost block (6:30–9:30 pm) he confirms in Navigation. Booking again while one is planned changes nothing.
- **Things she mentions** are her gift ideas (the same `giftidea` rows as everyone else's), so they show with her birthday and your anniversary. The home wishlist's `for_person` stays for things to save up for.
- **Her break day** has a rhythm too (every 2 months by default). "Plan one" puts a 9–5 ghost block, "Break day for" and her name, on the next free weekend day. If he declines the block, the nudge comes back.
- **No AI.** Plain rules; Hugo can see when the last date night was in chat.

### D32 — 2026-12-07 · The Quarters: family and friends
- **Typed in, not imported.** Marcus adds his people himself (a new `person` table, not the work-contacts `contact` table). Family and friends now; his wife (`partner`) and the kids (`child`) use the same table in slices D and E.
- **Catch-up rhythm:** none, weekly, fortnightly, every 3 weeks, monthly, every 2, 3 or 6 months. When it's been longer, "Catch up with Tom" joins Pressing, gently: never counted as overdue or shown in red. A new person waits a full round before the first nudge. "In touch today" (on the row, on Pressing, on the Bridge or in their editor) starts the clock again.
- **Key dates come round each year.** Birthdays are set on the person; anniversaries and other days in "Coming up". The year is optional ("turning 40" only when known). Each joins Pressing two weeks ahead by default, with the number of gift ideas; "Sorted" drops it until next year. 29 Feb falls on the 28th in other years.
- **Gift ideas** are kept per person and saved with the person (one queued write). Tap marks one bought; removing hides it.
- **Get-togethers:** a title, day, optional time and place, who from his people, and a guest list with who's bringing what. Planned ones join Pressing two days ahead. "It happened" counts everyone ticked as in touch that day (never a future day).
- **Hugo** mentions a catch-up, a date or a get-together once, on the morning it starts pressing, inside the daily budget; he can read the people list in chat.

### D31 — 2026-12-07 · The Quarters: home
- **A Home chip** sits between Pressing and Life admin, with five cards: Jobs, Shopping, Projects, Wishlist, and Warranties and manuals.
- **Jobs repeat by days** (every week, fortnight, month, 3 months, 6 months, year, or any number). Done rolls the next date on from when it was due, past today, and records the day it was done. A job joins the pressing list a set number of days ahead (default: on the day).
- **Bin night:** a job marked "the evening before" shows on the Bridge from 4 pm the day before ("Bins out tonight"); Done there rolls it. Hugo's morning nudge leaves jobs out, so bins never become a notification.
- **Warranties** join the pressing list in the 30 days before cover ends; they have no Done, only edit or remove. Links point to a manual or receipt; no files are stored.
- **Wishlist → savings goal:** "Save for it" makes one Vault goal ("Save for X", the price as the target) and links it; a wish needs a price first. Wishes carry `for_person` so his wife's wishlist (slice D) uses the same table.
- **Shopping is one list:** house lines live in the Quarters; the Kitchen's grocery lines show under "Groceries" and tick through the Kitchen, so there is still one grocery list.
- **No AI.** Plain rules; Hugo can read home jobs and projects in chat.

### D30 — 2026-12-07 · The Quarters: life admin and the pressing list
- **Sections, one at a time.** The Quarters opens on "Pressing" with chips for each section (Life admin now; home, people, kids and trips as later slices land), so the room never shows everything at once.
- **Life admin** is renewals, appointments, enrolments and documents. Each has a due date (a document's is optional, an expiry), how far ahead to warn (a month for renewals, two days for appointments, three weeks for enrolments by default), and an optional repeat in months. A document records where it's kept, never the document itself.
- **Done rolls a repeating renewal on** by its repeat (paid early still counts for this round); anything else is finished. Remove hides a row.
- **The pressing list** is everything whose warning window has started or that is overdue, most urgent first. Later slices add their own items to it.
- **Budget, not noise.** Only the top pressing item is offered to the Bridge, where the Bridge's own scoring decides if it shows; "Done" there ticks it in the Quarters. Steward Hugo mentions things once, on the morning they start pressing or fall due, inside the daily notification budget and never in quiet hours or calm mode.
- **No AI.** Plain rules run all of it. Hugo can see the list in chat (read only); Marcus makes every change himself.
