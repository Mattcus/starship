# Phase 4 — Gym, Kitchen and Observatory: "look after the body and the head"

**Status: approved by Marcus on 2026-12-07** (answers below). Slices A–H merge automatically, one after another; slice I waits for the paid account.

**Goal:** three rooms that run on plain rules day to day, the same way the Wardrobe does. The Observatory is a calm room for mood, rest and reflection, home of the Wellbeing Officer. The Kitchen has a daily kilojoule gauge that fills as Marcus logs food. The Gym plans workouts around his free time and recovery, logs them, and suggests the next weight. AI helps with setup (writing the training plan, reading a meal photo) and chat; it never runs the day.

**Built while we wait for the paid developer account.** As in Phases 1–3, everything is built and checked in the simulator against the preview server. Apple Health in the simulator uses sample data. Anything that needs the paid account, the real phone or a real Apple Watch goes on `docs/needs-paid-account.md` (slice I). Each slice is its own branch and pull request.

**Already there (reuse, don't rebuild):**
- the Gym, Kitchen and Observatory rooms in the carousel (dimmed). Switching one on seats its crew member automatically (D16): Coach Rafe, Cook Remy, and the Wellbeing Officer (Maya keeps her seat);
- the day type, including `low_energy` and `sick`, and the time-of-day segments (`/api/v2/context`), free slots and ghost blocks in Navigation;
- habits and routines (Phase 1F), the wins already recorded by quests and missions, the suggestion budget, approvals and the Claude caps;
- the weather (`/api/v2/weather`), for outdoor runs.

**Out of scope:**
- the meal-plan → grocery list sharing with the Quarters' shopping (Phase 5; the Kitchen keeps its own list for now);
- progress photos (Marcus said no);
- voice notes in the captain's log (he types);
- Siri, widgets and Live Activities (Phase 6 or the paid list);
- final diorama art.

## Slices, in build order

The Observatory goes first: it needs no Apple Health and is useful straight away. The Kitchen and Gym share one Apple Health bridge (slice C).

### A. Observatory: calm, check-ins, breathe (no AI)
1. **Calm mode.** One tap silences every crew member for 1 hour, tonight or all day. Nothing from the crew gets through the suggestion budget until it ends (Marcus's own reminders and calendar alerts still do). Shown as a small moon on the Bridge while it's on, with "End now".
2. **Check-ins.** A two-tap mood and energy check (1–5 each), from the Observatory or the Bridge. Low energy suggests switching the day to "low energy" (one tap, never automatic), which already eases the Bridge's top three and the outfit pick.
3. **Breathe and reset.** Pre-made breathing exercises (box breathing, 4-7-8, a slow exhale) for 2, 5 or 10 minutes, drawn as a calm animation with a gentle haptic on each breath. No AI and no network.

### B. Observatory: the logs, load and rest
4. **Captain's log.** A one-line entry or a longer one, typed. An occasional gentle prompt ("What went well today?"), never required, at most once a day.
5. **Wins log.** Collected automatically: finished quests and missions, workouts, freedom milestones, saved outfits worn, habit streaks. Marcus can add his own. Grouped by week, for the days it feels like nothing is getting done.
6. **Load view.** This week across every room: events, missions due, open invoices, workouts planned, as one simple picture (light / normal / heavy per day). Plain rules pick what could move, drop or be delegated; the Wellbeing Officer can say it in chat, and any change is an approval card.
7. **Rest planning.** "Plan an evening off" or "a rest day" makes a protected block in Navigation (a ghost block he confirms), and the crew stay quiet in it.
8. **Wind-down.** An evening routine (using Phase 1 routines) with a screen-off reminder at a time he sets, inside the suggestion budget.

### C. The Apple Health bridge (phone)
9. **Read** (with Marcus's permission, on the phone): sleep, resting heart rate, active energy, workouts, steps, body weight, and dietary energy (so Lifesum keeps working in the meantime, as the design doc says).
10. **Sent to the ship as daily totals** (one row per day per kind), so the Kitchen, Gym and Bridge can use them from the server and screens still load from cache. Raw samples stay on the phone.
11. In the simulator, sample data is added by a debug button so every screen can be checked.

### D. Kitchen: the energy gauge and logging without AI
12. **Daily energy gauge in kilojoules.** The max is the base budget plus the kilojoules burnt through exercise (from Health). What he eats fills it. Macro rings (protein, carbs, fat) underneath. Light-touch: no red, no guilt, just "room for about a snack".
13. **Logging without AI:** search a food (Open Food Facts, free, no key; Australian products and kilojoules first), recent and favourite foods, saved meals and recipes, and quick add (just kilojoules). Logged meals are queued offline like everything else.
14. **The Cook** can mention the gauge in chat when asked; no nudges beyond one optional evening check, inside the budget.

### E. Kitchen: photo logging and meal plans
15. **Photo logging.** Snap or pick a meal photo; the Cook estimates the foods, portion, kilojoules and macros in one call (home model first if it reads photos, then Claude inside the caps). It shows as "suggested" with a portion slider; nothing counts until Marcus accepts. Caps reached: it waits, and he can log it by hand.
16. **Meal plan and grocery list.** Plan the week's dinners from saved recipes; the grocery list is built from them (plain rules), with ticks.

### F. Gym: the training planner and logging
17. **Training plan.** Set up once with the Coach in chat (goal, days a week, gym or home, equipment, any injuries). The plan is stored as plain data (days, exercises, sets, reps, starting weights). The Coach can propose changes; Marcus approves.
18. **Fitted to the day (rules):** the next workout goes into a free slot that suits it, skipped or shortened on sick, low-energy or poor-sleep days, and an outdoor run checks the weather.
19. **Logging on the phone:** start a workout, tick each set (weight and reps prefilled), and a rest timer starts by itself. Works offline.
20. **Progressive overload (rules):** hit every rep at a weight twice → the next session suggests a bit more; miss twice → stay or ease back.

### G. Gym: the build tracker
21. **Build tracker** on a game-style scale (average → athletic → muscular), from tape measurements, key lifts and consistency, all entered or logged in the app. Shows a trend, not a daily judgement.
21a. **An estimate from those numbers** (plain formulas, clearly labelled as a guess): body fat from waist, neck and height (the US Navy tape method), lean mass and a lean-mass index from that plus weight and height, and strength as key lifts against body weight.
22. Workouts count toward the wins log and the Health goal on the Bridge.

### H. The Apple Watch workout app (simulator)
23. A watchOS companion: the current exercise with sets, reps and weight, tick a set with a tap, the rest timer with a wrist tap when it's time to go again. Built and checked in the Watch simulator; it syncs with the phone app.

### I. Needs the paid developer account, the real phone or a real Watch (last; goes on the paid-account list)
24. Apple Health with Marcus's real data, and **writing** workouts and meals to Health.
25. The Watch app on his wrist, with heart rate and kilojoules burnt during a workout.
26. Barcode scanning with the real camera, and photo logging with the real camera.
27. Notifications with buttons: the evening check, wind-down, "workout in 30 minutes".

## Data changes (all additive)
- New tables: `checkin` (mood, energy), `calmperiod`, `logentry` (captain's log), `win` (his own; automatic wins are read from where they happen), `healthday` (daily totals per kind), `food` (cached from Open Food Facts, plus his own), `meallog`, `recipe`, `mealplan`, `groceryitem`, `trainingplan`, `workout`, `workoutset`, `bodymeasure`.
- New fields on the financial-style profile for the energy budget (or a small `energyprofile` table).
- Backed up before every merge; documented in `docs/data-model.md`. Nothing is renamed or dropped.

## Marcus's answers (2026-12-07)
1. Order: Observatory, then Kitchen, then Gym.
2. Kilojoule budget: worked out from height, weight, age and activity, with a manual override.
3. Build tracker: tape measurements and lifts, plus an estimate from those with weight and height (21a). No progress photos.
4. Training: set up with the Coach in chat.
5. Merge each slice (A–H) and move to the next automatically.

## The questions as asked (suggested answer in bold)
1. **Order:** **Observatory first, then Kitchen, then Gym**, or start with the Gym or Kitchen?
2. **Kilojoule base budget:** **worked out from height, weight, age and activity (he can override it)**, or he just types the number Lifesum gives him?
3. **Build tracker:** **tape measurements and lifts only**, or progress photos too (the design doc's open question)?
4. **Training:** **set up with the Coach in chat** (goal, days a week, gym or home), or does he already follow a programme to copy in?
5. **Auto-merge:** may Phase 4 slices A–H merge without asking, like Phase 3? (**Yes**, paid-account slices still ask.)

## Acceptance checklist (Marcus ticks these on his phone)
- [ ] One tap quiets the whole crew for an hour, tonight or all day.
- [ ] I can check in my mood and energy in two taps, and a low-energy day eases the rest of the app when I say so.
- [ ] I can do a 2, 5 or 10-minute breathing exercise with no signal.
- [ ] I can write in the captain's log, and my wins are collected for me.
- [ ] I can see how heavy my week is and plan an evening off that the crew respect.
- [ ] The Kitchen shows my kilojoules for the day, including what I burnt, and I can log food without AI.
- [ ] I can log a meal from a photo and fix it before it counts.
- [ ] The Gym fits my next workout into my day, I can tick off sets with a rest timer, and it suggests the next weight.
- [ ] My build tracker shows a trend from my measurements and lifts.
- [ ] The web app and widget still work.
