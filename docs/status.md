# Status and handoff

Where things stand, so any Claude session can pick up without the earlier chats. Update this at the end of each working session.

## 2026-12-09: Art library for hand-made art

- Marcus's Illustrator working file, **iCloud Drive › Starship Art › Starship Art Library.ai**, with every piece of today's art (150 pieces, 210 artboards with templates, references and previews) laid out to redraw. How it works and how to rebuild it: `docs/art-assets.md`.
- The app's drawing code can now draw crew parts, room parts and clothes one at a time, for the export. The room screens and Wardrobe mirror mix their colour wash into the glass instead of laying it on top. That looks the same and exports cleanly.
- Tests: iPhone 185 passed (the export runs only when asked). The app looks unchanged in the simulator.

## 2026-12-08: Catch-up slice E: Reduce Motion and larger text (D44)

- With Reduce Motion on, the carousel snaps one room per swipe without spinning, the milestone celebration just fades in, and the breathing circle glows instead of growing.
- Text follows the phone's text size, up to about twice the standard size; the home screen stops a little earlier. The pairing screen now scrolls instead of cutting words off.
- Tests: server 546 passed; iPhone 184 passed. Checked in the simulator with Reduce Motion on and the largest text size: pairing, home (a fast flick moved exactly one room), the Bridge, Navigation and Settings. Some long words hyphenate in narrow chips at the biggest size ("Cre-ative"), but nothing that matters is cut off.

## 2026-12-08: Catch-up slice D: bank statements into the Vault (D43)

- Vault › Spending: import a bank CSV from Files, check what's new before saving, and see the month's spending by category. Re-importing never doubles up. Tap a line to correct its category; that teaches the rule for that merchant.
- Also fixed: the app's folder now shows in Files › On My iPhone › Starship (it didn't, so the phone backups weren't reachable there).
- Tests: server all pass; iPhone all pass. Checked in the simulator on the preview copy: the empty state, the Spending screen after importing a sample statement, opening a category, and correcting a line (the totals regroup and the ship saves the rule). **Not checked:** picking the file in the simulator's Files picker (it wouldn't list the file), so the import sheet itself needs a look on the phone.

## 2026-12-08: Catch-up slice C: app-wide Settings (D42)

- Settings now shows whether the ship is online and when it last answered, Claude spending this month against the cap (read only, with a warning from 80%), and the notification budget and quiet hours (editable).
- "Export everything" makes one JSON file of every table, with tokens, keys and push details left out, ready to share.
- Tests: server all pass; iPhone all pass. Checked in the simulator on the preview copy: the status row, spending, changing the daily budget (kept after a relaunch), and exporting.

## 2026-12-08: Catch-up slice B: evening wrap and Sunday planning (D41)

- From 7 pm the Bridge shows an evening card: what got done today, tomorrow at a glance, and the wind-down time. "Not tonight" hides it.
- On Sundays the Bridge offers "Plan the week" with Nova: look back, pick one or two focus goals, go through suggested blocks, see what's coming up, lock it in. Any other day a small row opens this week's plan. Focus goals' missions score higher on the Bridge all week.
- Tests: server all pass; iPhone all pass. Checked in the simulator on the preview copy: the evening card, every planning step, suggesting and skipping blocks, and locking in.

## 2026-12-08: Catch-up slice A: "Why am I seeing this?" and "Not relevant" (D40)

- Each top-three row on the Bridge has a small info button (or long-press) that shows why it's there, e.g. "Office day · next up in JetLance: Launch to Steam", with a "Not relevant" button.
- Three "Not relevant" on the same kind on the same kind of day quietens it; Settings › Quietened on the Bridge lists them with "Bring back".
- Tests: server all pass; iPhone all pass. Checked in the simulator on the preview copy: the reason line, three "Not relevant" quietening studio missions on office days, the Settings list, and "Bring back".
- Spec for the whole catch-up round: `docs/catch-up.md`. Each slice is its own PR; Marcus decides when they merge.

## 2026-12-08: Backups off the Mac mini and on the phone (D39)

- Each nightly backup is now also copied (compressed) to iCloud Drive › Starship Backups, and to any drive set in `STARSHIP_BACKUP_COPIES`. Off the Mac it keeps 14 nights plus a year of month-ends.
- The phone keeps the newest backup (latest three) in Files › On My iPhone › Starship › Ship backups, checked once a day when the app opens. Settings › Backups shows every place, with "Save a copy now" and "Send the newest copy".
- `backend/scripts/restore.sh` lists the backups and restores one (or a file from the phone), keeping the current database first.
- Also fixed: the cache safety net from this morning used a percent-encoded path ("Application%20Support"), so it couldn't have moved a bad cache aside. It does now.
- **To check after the first night:** Settings › Backups shows iCloud Drive with a tick. If it says the Mac may need to allow access, allow "Starship Menu" to use iCloud Drive in System Settings › Privacy & Security › Files and Folders.

## 2026-12-08: Quick scan fixes

- The two long-standing test failures were the tests, not the app: one used a fixed November date, the other read the outfit before checking it was tomorrow's (after 7 pm). Both now work any day, any time. Server tests: all pass.
- The phone's offline cache can no longer crash the app at launch: if it can't be opened, the old file is moved aside and a fresh one starts.
- The carousel header's "Morning" / "Office day" label no longer breaks mid-word or gets cut off; the date line now runs under the buttons.

## 2026-12-07: Wardrobe mannequin follows "Wearing this"

- The big mannequin now shows what Marcus said he's wearing that day (an alternative, a saved outfit or his own from Try it on), with "Wearing it". Sasha's pick moves under "Or" as "Sasha's pick" so he can go back to it. The Bridge's morning outfit does the same.
- Each new day has nothing logged yet, so the mannequin starts on the new pick every morning. After 7pm the card is already tomorrow's.
- Server: the pick carries an extra `wearing` outfit (additive). Phone builds it straight away, offline too.

## 2026-12-07: Phase 5 slice I (goal rewards) built. Phase 5 A–I done; J waits for the paid account.

- **Trophy room** from a trophy button on the Bridge (with a count of new ones): trophies and badges with what each was for and when, counts, and what the next one unlocks. Plain rules: finished quests, achieved goals, skill levels 5 and 10, freedom milestones, habit and routine streaks, workout and Rec Room counts.
- **Unlocks:** each trophy or badge unlocks the next decoration or crew look in turn. Decorations are placed in any room (two each) and drawn into its diorama; crew looks (captain's hat, crown, space helmet, star shades, flight jacket, silver top, silver hair, gold background) show in the look editor, locked until earned.
- **Real treats** (off by default): his own treat for a quest, goal or anything, with the Vault's "spare this month" check.
- Server: tables `trophy`, `unlock`, `treat`, `rewardsettings` (migration 0052); `app/rewards.py`; routes `GET /api/v2/rewards`, `POST /api/v2/rewards/seen`, `PUT /api/v2/rewards/decor/{key}`, `PUT /api/v2/rewards/treats-on`, `PUT /api/v2/rewards/treats`, `DELETE /api/v2/rewards/treats/{id}`; a check every 3 hours; `trophies` on the Bridge; `decor` on each carousel room. Phone: `Rewards/`, `Carousel/Decor.swift`, new avatar options. Decision D38.
- Slice J (notifications with buttons, Reminders sync, the share sheet, camera photos) is on `docs/needs-paid-account.md`.
- Tests: backend 512 pass (the same two known failures); iPhone 158 pass. Checked in the simulator: two trophies from finished side quests on the preview copy, placing the plant in the Gym (it shows in the diorama), turning treats on and adding headphones for Bravado Score, and the captain's hat unlocked in Quinn's look editor with the crown and helmet locked.

**Next:** Phase 5 is built apart from slice J. Waiting on Marcus: the paid developer account (everything on `docs/needs-paid-account.md`), and his own TMDB and RAWG keys for the release tracker.

## 2026-12-07: Phase 5 slice H (Library) built

- **The Library opens:** add a skill (area, why, weekly target); each card shows its level bar, the steps to reach the next level, "All levels", and practice for the week. **Ask Iris** writes a 10-level checklist as an approval card in her chat; the room links to it while it waits. Ticking every step of a level moves the skill up. **Log practice**, **Find a time** (a 30-min ghost block in Navigation) and a **learning list** with progress.
- Server: tables `skill`, `skilllevel`, `practicelog`, `learnitem` (migration 0051); `app/library.py`; routes `GET /api/v2/library`, `PUT /api/v2/library/{skills|steps|practice|learning}`, `POST /api/v2/library/steps/{id}/tick`, `POST /api/v2/library/skills/{id}/{ask-iris|find-time}`, `DELETE /api/v2/library/{kind}/{id}`; a daily 6:20 am practice offer; the carousel glance; chat context; the `propose_skill_levels` approval card. Phone: `Rooms/Library/`. Decision D37.
- Tests: backend 507 pass (the same two known failures); iPhone 153 pass. Checked in the simulator: adding Guitar, Find a time (Mon 8:08 pm, waiting in Navigation), Ask Iris (the local model wrote the checklist on the preview server), approving it in her chat, and ticking the three level 1 steps to reach Level 1.

**Next:** Phase 5 slice I (goal rewards).

## 2026-12-07: Phase 5 slice G (Rec Room) built

- **The Rec Room opens:** "I've got…" chips (20 min to 2 hr) pick what fits from his own list; **Now playing** with progress, "Watched it" (next episode, rolling into the next season) and "Finished" with a star rating; **Up next** with a play button to start one; **Finished** folds away underneath. An editor for kind, title, where it's at, season and episode (or chapter, or percent), sitting length, "Needs focus" and notes.
- **Release tracker:** "Coming up" and "You might like" shelves with Add to list and Not for me, and Check now. It needs Marcus's own `TMDB_API_KEY` and `RAWG_API_KEY` in the live `.env`; until then the room says so.
- Server: tables `recitem`, `releasewatch` (migration 0050); `app/rec.py`; routes `GET /api/v2/rec`, `PUT /api/v2/rec/items`, `POST /api/v2/rec/items/{id}/{next|finish}`, `DELETE /api/v2/rec/items/{id}`, `POST /api/v2/rec/releases/check`, `POST /api/v2/rec/releases/{id}/{add|not-for-me}`; a daily 6:15 am check; the carousel glance; chat context. Phone: `Rooms/Rec/`. Decision D36.
- Tests: backend 500 pass (the same two known failures); iPhone 149 pass. Checked in the simulator: picks for 45 min, "Watched it" on Severance (S2 E3 → E4), finishing Piranesi at 4 stars, and adding The Bear as needing focus.

**Next:** Phase 5 slice H (Library).

## 2026-12-07: Phase 5 slice F (Quarters: trips) built

- **Trips chip** in the Quarters: a card per trip with where, when and how many nights; the budget with **Save for it** (a Vault savings goal); **Bookings** (a starter checklist, tick as you go, add your own with cost and reference); **Packing** ("Add my usual list", tick as you pack, "Make this my usual list", and the Stylist's pick with "Pack these"); and an **Itinerary** whose timed items wait in Navigation as ghost blocks. Past trips fold away underneath.
- Pressing gently lists bookings still open in the month before a trip and "Pack for …" in the last two days; tapping one opens Trips.
- Server: tables `trip`, `tripitem` (migration 0049); routes `PUT /api/v2/quarters/trips`, `PUT /api/v2/quarters/tripitems`, `POST /api/v2/quarters/tripitems/{id}/tick`, `POST /api/v2/quarters/trips/{id}/{goal|pack-usual|save-usual|pack-outfit}`, `DELETE /api/v2/quarters/{trips|tripitems}/{id}`. The Quarters screen adds `trips`. Phone: `QuartersTripsView.swift` (with `TripEditor`, `TripItemEditor`). Decision D35.
- Tests: backend 494 pass (the known date failure, plus `test_wearing::test_the_api`, which fails on main too after 7 pm because the outfit switches to tomorrow); iPhone 145 pass. Checked in the simulator: planning Noosa with a $3,000 budget, ticking Flights, adding the usual packing list, Save for it (a "Trip: Noosa" goal in the Vault) and a 9 am dinner that became a waiting ghost block.

**Next:** Phase 5 slice G (Rec Room).

## 2026-12-07: Phase 5 slice E (Quarters: kids) built

- **Kids chip** in the Quarters: a card per child with kinder or school, age and birthday, **Routines** (bedtime, mornings; Done right there, and they run on the Bridge too), **Milestones** with dates, and **Appointments and enrolments** (their Life admin items). **Things to do with the kids** shows the next free day off, its forecast and ideas that suit it, with "We did it". "Add another child" adds a second.
- Server: `person.school` and `school_info`, table `milestone` (migration 0048); routes `PUT /api/v2/quarters/milestones`, `DELETE /api/v2/quarters/milestones/{id}`, `POST /api/v2/quarters/ideas/{id}/used`; `POST /api/v2/routines` takes `child`. The Quarters screen adds `kids`. Phone: `QuartersKidsView.swift` (with `MilestoneEditor`), a child-aware `PersonEditor`. Decision D34.
- Tests: backend 489 pass (the known date failure); iPhone 140 pass. Checked in the simulator: adding Flynn at Little Gum Kinder, a bedtime routine (saved as a routine tagged `child-1` in the Quarters) and a milestone.

**Next:** Phase 5 slice F (Quarters: trips).

## 2026-12-07: Phase 5 slice D (Quarters: his wife) built

- **Her chip** in the Quarters (her name once she's added): **Date night** (when the last one was, the next free evening and its forecast, ideas that suit it with **Book**, "We had one tonight", and the full idea list), **Things she mentions** (type one in; tap when bought), **A break day for her** ("Plan one on the next free weekend day") and **Her dates**.
- Booking makes a planned date night and a ghost block in Navigation; a break day is a 9–5 ghost block. Pressing gently asks for a date night or a break day when one is due, and Done there logs or plans it.
- Server: `person.datenight_days` and `break_days`, table `activityidea` (migration 0047); routes `PUT /api/v2/quarters/ideas`, `POST /api/v2/quarters/partner/date-night`, `POST /api/v2/quarters/partner/break-day`, `DELETE /api/v2/quarters/ideas/{id}`. The Quarters screen adds `partner`. Phone: `QuartersPartnerView.swift` (with `IdeaEditor`), a partner-aware `PersonEditor`. Decision D33.
- Tests: backend 483 pass (the known date failure); iPhone 136 pass. Checked in the simulator: adding her, adding an idea, booking it for Friday (a planned date night and a 6:30 pm ghost block on the ship) and planning a break day (a ghost block on the next free weekend day).

**Next:** Phase 5 slice E (Quarters: kids).

## 2026-12-07: Phase 5 slice C (Quarters: family and friends) built

- **People chip** in the Quarters: **Coming up** (birthdays, anniversaries and other days in the next two months, with gift-idea counts and "Sorted"), **Family** and **Friends** (relationship, when you were last in touch, the catch-up rhythm and birthday; "In touch" when it's been too long), and **Get-togethers** (plan one with who's coming and what they're bringing, or log one; "It happened" counts everyone as in touch).
- A person's editor holds their birthday (year optional) and gift ideas. Pressing now includes due catch-ups (gently, never "overdue"), dates inside their reminder window, and get-togethers in the next two days. Hugo mentions them once in the morning, inside the budget.
- Server: tables `person`, `keydate`, `giftidea`, `gathering` (migration 0046); routes `PUT /api/v2/quarters/{people|dates|gatherings}`, `POST /api/v2/quarters/people/{id}/in-touch`, `POST /api/v2/quarters/{dates|gatherings}/{id}/done`, `DELETE /api/v2/quarters/{people|dates|gatherings}/{id}`. The Quarters screen adds `people`. Phone: `QuartersPeopleView.swift`, `PeopleEditors.swift`. Decision D32.
- Tests: backend 475 pass (the known date failure); iPhone 131 pass. Checked in the simulator: the People chip and its cards, adding Tom (family) with a gift idea, which saved to the ship with the idea attached.

**Next:** Phase 5 slice D (Quarters: his wife).

## 2026-12-07: Phase 5 slice B (Quarters: home) built

- **Home chip** in the Quarters with five cards. **Jobs:** repeating jobs (bins, mowing, filters…) with how often and when next; Done rolls them on. "Remind me the evening before" puts bin night on the Bridge from 4 pm the day before. **Shopping:** a quick-add house list with the Kitchen's groceries shown underneath (ticking them ticks the Kitchen's list); Clear ticked. **Projects:** a few steps each, a budget, Finished. **Wishlist:** prices, and "Save for it" makes a Vault savings goal. **Warranties and manuals:** where bought, when cover ends (on the pressing list for its last 30 days), and a link.
- Pressing now includes due jobs and ending warranties; tapping one opens Home.
- Server: tables `homejob`, `homeproject`, `wishitem`, `warranty`, `shoppingitem` (migration 0045); routes `PUT /api/v2/quarters/{jobs|projects|wishes|warranties}`, `POST /api/v2/quarters/jobs/{id}/done`, `POST /api/v2/quarters/wishes/{id}/goal`, `DELETE /api/v2/quarters/{kind}/{id}`, `POST|PATCH /api/v2/quarters/shopping…`, `POST /api/v2/quarters/shopping/clear-ticked`. The Quarters screen adds `home`. Phone: `QuartersHomeView.swift`, `HomeEditors.swift`. Decision D31.
- Tests: backend 467 pass (the known date failure); iPhone 124 pass. Checked in the simulator: the Home chip and its empty cards, adding a job (it showed "Today · Every 3 months" with Done), and Done rolling it to 8 Mar 2027.

**Next:** Phase 5 slice C (Quarters: family and friends).

## 2026-12-07: Phase 5 slice A (Quarters: life admin and the pressing list) built

- **The Quarters is open** (it switches on the first time, like the Gym, and seats Steward Hugo). It opens on **Pressing**, with a chip for **Life admin**; later slices add Home, People, Kids and Trips chips.
- **Life admin:** renewals, appointments, enrolments and documents, each with who it's for, a due date, a "remind me" window and an optional repeat. Documents say where they're kept. Tap a row to edit; long-press for Done or Remove. Done rolls a yearly renewal to next year.
- **Pressing:** everything inside its reminder window or overdue, with a Done button. The carousel shows "N things pressing". The top item can take a Bridge slot (Done there ticks it here). Hugo mentions new ones once, in the morning, inside the daily budget.
- Server: `quarters.py`, table `adminitem` (migration 0044), routes `GET /api/v2/quarters`, `PUT /api/v2/quarters/admin`, `POST /api/v2/quarters/admin/{id}/done`, `DELETE /api/v2/quarters/admin/{id}`. Phone: `Rooms/Quarters/`. Decision D30.
- Tests: backend 461 pass (the known date failure); iPhone 119 pass. Checked in the simulator: the Quarters opens with Hugo, adding "Car rego · Mazda" due today shows on Pressing, and Done rolled it to 7 Dec 2027.

**Next:** Phase 5 slice B (Quarters: home).

## 2026-12-07: Gym plan editor (places, equipment, edits in the app) built

- **Edit plan** (in the plan card): rename it, set days a week, pick where, and change each day: add, remove and reorder exercises; sets, reps, starting weight and rest; "Swap for" lists moves in the same pattern that the place can do. Add workout days or runs. Saves straight away (no card); the old version is kept.
- **Places and equipment:** a Gym and Home to begin with; add more (say, a hotel or another gym) and tick what each has. Changing the kit swaps any exercise the plan can no longer do there.
- **Today somewhere else:** "At Gym" on the Today card is a menu; pick Home and today's workout is fitted to Home's kit (it lists the swaps), without changing the plan. Back to the plan any time.
- **Starter plans** now run 1 to 6 days, from the chosen place's kit.
- Server: `gym_library.py` (exercise library, swaps), table `gymplace` (migration 0043), routes `PUT /api/v2/gym/plan`, `PUT /api/v2/gym/places`, `DELETE /api/v2/gym/places/{key}`, `POST /api/v2/gym/today`. The Gym screen adds `locations`, `equipment`, `patterns`, `library`, and `next.place` / `next.swaps`. The coach sees the places and kit. Phone: `PlanEditorView.swift`. Decision D29.
- Tests: backend 454 pass (the known date failure); iPhone 115 pass. Checked in the simulator: adding a bench and pull-up bar to Home, a 2-day gym plan, "Today at Home" swapping bench → dumbbell bench, pulldown → pull-ups, seated row → dumbbell row, then editing Upper body (4 sets of bench, a custom "Face pulls") and saving: the ship changed the plan in place and kept the old version.

**Next:** Phase 4 slices A–H and the plan editor are done. Slice I waits for the paid account.

## 2026-12-07: Phase 4 slice H (Apple Watch workout app, simulator) built

- **Watch app** (`StarshipWatch`, watchOS 26): "Next up" shows the plan's next workout once the phone has opened the Gym. Start it, and each set shows weight and reps with ± and Done; then the rest timer with Skip rest and a tap on the wrist when it ends; then Finish, which hands it to the phone to log. Runs get a simple timer.
- **Sync:** the phone and the Watch share one workout through WatchConnectivity; the newer change wins, and a finished or cancelled workout stays closed (D28). Only the phone talks to the ship.
- Shared code in `ios/Shared/WorkoutCore.swift`; phone side in `Core/Watch/` (`WorkoutStore`, `WatchLink`). The Gym's workout screen now uses `WorkoutStore`.
- Not embedded in the phone app yet; that, the wrist and heart rate wait for the paid account (paid list, item 25).
- Tests: iPhone 111 pass (5 new sync tests); the Watch target builds. Checked in the simulator: the phone's Gym flow after the change (start plan, tick, nudge to 42.5 kg, rest timer, Finish, Monday ticked). **Not yet checked:** the Watch screens and live sync in the paired Watch simulator, because simulator access to the Watch wasn't granted in the session. Worth a look next time.

**Next:** Phase 4 slices A–H are done. Slice I waits for the paid account (`docs/needs-paid-account.md`, section 6).

## 2026-12-07: Phase 4 slice G (Gym: build tracker, workouts as wins, Health goal) built

- **Build card** in the Gym: where you sit on average → athletic → muscular, which way it's heading over the last month, and a 12-week trend line. Below it, the parts (lean-mass index, strength against body weight for the big barbell lifts, consistency) and "A guess: body fat about 16%, lean mass 67 kg" (US Navy tape method, clearly labelled).
- **Measure:** waist, neck, hips, chest, arm, thigh or weight, with a tip for each. Each shows the latest and its change over 4 weeks; long-press to remove the last one. "Height" appears until height and formula are set (shared with the Kitchen). A new weigh-in also updates the Kitchen's weight.
- **Wins and the Bridge:** every workout is a win in the captain's log. "Show my weekly workouts on the Bridge" adds a Health goal, "Train 3 times a week", filled in by this week's workouts.
- Plank and other timed moves now say "30 s", and bodyweight moves don't show weight buttons.
- Server: `build.py`, table `bodymeasure` (migration 0042), routes `POST /api/v2/gym/measures`, `DELETE measures/{id}`, `POST body`, `POST goal`; the Gym screen carries `build`. Phone: `BuildModels.swift`, `BuildViews.swift` (Swift Charts for the trend).
- Tests: backend 449 pass (the known date failure); iPhone 106 pass. Checked in the simulator: setting height, a waist from the phone reaching the ship, the scale reading Athletic and "Building" with a 5 cm smaller waist than a month ago, body fat 16.1%, and the goal button making "Train 3 times a week".

**Next:** slice H (Apple Watch workout app in the simulator) on `phase-4/watch`.

## 2026-12-07: Phase 4 slice F (Gym: training plan, workout logging, next weight) built

- **Gym room** (on the carousel between the Vault and the Kitchen): with no plan, pick "At a gym" or "At home" and 2–4 days, then "Start this plan", or tap Rafe to write a fuller plan in chat (it comes as an approval card).
- **Today card:** the next day in the plan, whether to go, shorten or rest (sleep, energy, check-ins, the week so far), a free slot from the calendar, the weather for runs, and each exercise with its weight and why (↑ when it goes up). Start, Skip today, or "Start anyway" on a rest day.
- **The workout screen:** tick each set, nudge weight and reps, a rest timer (+30 s, Skip, a buzz when it ends). A changed weight carries to the sets still to do. Kept on the phone if the app closes; sent once at Finish, queued with no signal. Runs get a simple timer.
- **Week dots, the plan, and recent workouts** (long-press to remove). Logged workouts feed the Kitchen's "burnt" when Apple Health has less.
- Server: `gym.py` (plan, fit, next weight, logging), tables `trainingplan`, `workout`, `workoutset` (migration 0041), routes `GET /api/v2/gym`, `POST plan/starter`, `POST workouts`, `POST skip`, `DELETE workouts/{id}`. Crew tool `propose_training_plan`. Phone: `Rooms/Gym/`.
- Tests: backend 444 pass (the known date failure); iPhone 102 pass. Checked in the simulator: starting the 3-day gym plan, today's Upper body in a 6:15 pm slot, a workout with bench raised to 42.5 kg carrying to later sets, the rest timer counting down, Finish saving it and Monday ticked, next up Lower body.

**Next:** slice G (build tracker: tape, lifts, body-fat estimate; workouts as wins) on `phase-4/build`.

## 2026-12-07: Phase 4 slice E (Kitchen: meal photos, dinner plan, grocery list) built

- **Photo:** next to Log food. Pick a photo (the camera button appears on the real phone). It shows straight away as "The Cook is looking at it…" and counts for nothing yet. When the guess is in: name, about how many kJ, and "Check and log": rename it, slide the portion (a quarter to three times), or type your own kJ, then Log it. If the AI share for the day is used up, it says "Waiting for the Cook" and tries again later; "Log it myself" opens the normal log sheet.
- **Dinners and groceries** (a card in the Kitchen): pick a saved meal for each of the next 7 nights and how many serves. The grocery list adds up what those dinners need (Basmati rice 450 g…), plain rules. Tick as you shop, add your own lines, swipe to remove, "Clear ticked". All queued, so it works in the shop with no signal.
- Server: `kitchen_photo.py` (reads photos like the Stylist, inside the caps, every 15 min for waiting ones), plan and grocery rules in `kitchen.py`, tables `mealplan`, `groceryitem` and new `meallog` photo columns (migration 0040). Routes: `POST /api/v2/kitchen/photo`, `GET /api/v2/kitchen/photos/{name}`, `PATCH log/{id}` with `accept`/`portion`/`kj`, `PUT plan/{day}`, `POST groceries`, `PATCH groceries/{id}`, `POST groceries/clear-ticked`. Phone: `KitchenPhoto.swift`, `KitchenPlanView.swift`.
- Tests: backend 438 pass (the known date failure); iPhone 96 pass. Checked in the simulator: a photo reaching the preview ship and waiting (the preview never calls AI), a guess filled in by hand on the preview copy, the slider at 1.5× logging 4,200 kJ, planning curry and spaghetti, serves changing the amounts, a tick kept.

**Next:** slice F (Gym: the Coach's training plan, logging with a rest timer, next weight) on `phase-4/gym`.

## 2026-12-07: Phase 4 slice D (Kitchen: energy gauge and logging without AI) built

- **The Kitchen opens itself** with Remy in it. The carousel shows kilojoules left and a plain-words line.
- **Energy budget** (the slider button, or the setup card): height, weight, year born, body and an ordinary day work out the daily kilojoules, or "Use my own number" (say, Lifesum's). Weight comes from Apple Health when it's there.
- **The gauge:** budget plus what he burnt in workouts (Apple Health), filled by what he eats. Protein, carbs and fat rings underneath. No red: "Room for a proper meal", "Room for about a snack", and over budget is a soft second lap with "Tomorrow's a fresh start." If Apple Health has more food energy than his log (Lifesum), it uses that and says so.
- **Logging:** search Open Food Facts (Australian products first) or his own foods, Recent (remembers the last amount), Favourites, Saved meals, or Quick add (just kJ). Serves or grams, and the meal it belongs to. Every log is queued, so it works on the train. Long-press to remove; "Save as a meal" from a meal's + menu.
- **Remy** knows today's gauge in chat when food comes up. One optional evening "Log dinner?" (off by default, 7:30–9 pm, quiet in calm mode).
- Server: `kitchen.py`, `food_search.py`, tables `energyprofile`, `food`, `meallog`, `recipe` (migration 0039). Routes under `/api/v2/kitchen` (`profile`, `foods/search`, `foods/barcode/{code}`, `foods`, `foods/{id}`, `log`, `log/{id}`, `meals`, `meals/{id}`). Health now also sends `workout_kj`. Phone: `Rooms/Kitchen/`.
- Tests: backend 434 pass (the known date failure); iPhone 92 pass. Checked in the simulator: setup (10,130 kJ worked out), a live Open Food Facts search, logging Weet-Bix by serves, the gauge, rings and carousel moving, Recent remembering the amount.

**Next:** slice E (photo logging and meal plans) on `phase-4/kitchen-plans`.

## 2026-12-07: Phase 4 slice C (Apple Health bridge) built

- **Settings → Apple Health:** "Connect Apple Health" shows Apple's own permission sheet (read only). After that the phone sends daily totals when the app opens: sleep, resting heart rate, active energy, steps, weight, food energy and workouts. Never the raw readings. "Send today's totals now" and "Last sent" are there too.
- **Observatory:** the check-in card shows last night's sleep and resting heart rate, and "A short night. Go easy on yourself today." under 6 hours.
- **Simulator:** debug builds have "Add sample Health data" (two believable weeks) and "Clear sample Health data". Sample rows never replace real ones.
- **HealthKit is simulator-only for now** (the free team can't sign it for the phone). It goes on the paid list as Phase 4 item 24, with the Watch, the camera and notification buttons (25–27).
- Server: `health.py`, `healthday` table (migration 0038). `GET /api/v2/health`, `POST /api/v2/health/days`, `DELETE /api/v2/health/samples`; the Observatory screen has a `health` key. Phone: `Core/Health/HealthBridge.swift`, `Config/StarshipSimulator.entitlements`.
- Tests: backend 427 pass (the known date failure); iPhone 88 pass. Checked in the simulator: Apple's Health sheet, connect, sample data reaching the preview ship, sleep and heart rate in the Observatory.

**Next:** slice D (Kitchen: kJ gauge, food logging, photo logging) on `phase-4/kitchen`.

## 2026-12-07: Phase 4 slice B (Observatory: log, wins, week, rest, wind-down) built

- **Your week:** the next 7 days as bars, light / normal / heavy (no red). Plain rules: the day type, calendar time (not the day job's own events), missions due, invoices due and ghost blocks waiting. On heavy days it lists what could give: a mission that isn't a booked date can "Move to Sat" (the lightest later day), and a ghost block can be skipped. His own taps happen straight away.
- **Rest:** tap a day for "Evening off" (6–10 pm) or "Rest day" (8 am–10 pm). It goes into Navigation as a ghost block, and can be confirmed right there in the Observatory. Once confirmed, the crew stay quiet inside it the same way calm mode works (no "End now"; it ends by itself). A clash with an event doesn't stop it; the clash is noted on the block.
- **Captain's log:** type a line or more. In the evening, if there's no entry yet, a gentle question shows in the room ("What went well today?"). Never a notification; "Not today" hides it until tomorrow. "All entries" lists them; swipe to remove (kept, just hidden).
- **Wins:** collected for him from finished missions and quests, money in, freedom milestones, routines finished, habits kept up 3+ times a week and saved outfits worn, plus his own. This week in the room, every week in "See every week". Workouts join in slice F.
- **Wind-down:** a screen-off reminder at a time he sets (off until he turns it on), one nudge a day, inside the daily limit and never in quiet hours. Calm mode doesn't hold it back (it's his own reminder). "Set up a wind-down routine" makes a Phase 1 routine (dim the lights, tomorrow's top three, phone away, read) he can start from the room.
- **Maya** gets the week, how he's been and the wins in her chat; any change she suggests is an approval card.
- Server: `captains_log.py`, `week_load.py`, `logentry`, `win`, `observatorysettings` tables (migration 0037). New routes under `/api/v2/observatory/` (`log`, `log/{id}`, `log/prompt/hide`, `wins`, `wins/{id}`, `load/move`, `rest`, `winddown`). Phone: `ObservatoryWeekViews.swift`.
- Tests: backend 424 pass (the known date failure); iPhone 84 pass. Checked in the simulator: the week bars, Move to Sat, Evening off → ghost → confirm (the preview server can't write to iCloud, so confirming was checked by test), rest quieting the crew with the moon, a log entry, wins.

**Next:** slice C (the Apple Health bridge, sample data in the simulator) on `phase-4/health`.

## 2026-12-07: Phase 4 slice A (Observatory: calm, check-ins, breathe) built

- **The Observatory opens itself** (like the Wardrobe did) with Maya in it. Its window shows today's mood and energy, or the calm state.
- **Calm mode:** "For an hour", "Tonight" (until 7 am) or "All day" (until midnight). While it's on, no crew message, follow-up or speech bubble gets through and crew pushes are held back; Marcus's own reminders still come. A moon shows in the carousel header and a banner on the Bridge, both with "End now". A new choice replaces the running one.
- **Check-ins:** mood and energy (1–5 each), two taps and "Check in". Low energy (1 or 2) offers "Make it a low-energy day", one tap, never automatic, and not when the day is already low energy, sick or off. The last 7 days show under "Lately".
- **Breathe and reset:** box breathing, 4-7-8 and a slow exhale for 2, 5 or 10 minutes. A growing and shrinking circle with a soft tap on each step; the screen stays awake. No network.
- **Fixes:** a change made while the phone was still sending an earlier one now gets sent too (it used to wait for the next send). The carousel refreshes when you come back from a room.
- Server: `backend/app/observatory.py`, `calmperiod` and `checkin` tables (migration 0036). `GET /api/v2/observatory`, `POST`/`DELETE /api/v2/observatory/calm`, `POST /api/v2/observatory/checkins`; the carousel and Bridge have a `calm` key. The scheduler treats calm like quiet hours for the crew. Phone: `Rooms/Observatory/` (`ObservatoryRoomView`, `BreatheView`, `CalmBanner`, `ObservatoryModels`).
- Tests: backend 417 pass (the known date failure); iPhone 82 pass. Checked in the simulator: check-in, low-energy offer, calm on and off from the room and the Bridge, the moon, box breathing.

**Next:** slice B (captain's log, wins, load view, rest planning, wind-down) on `phase-4/logs`.

## 2026-12-07: Phase 4 spec approved

- `docs/phase-4.md`: Gym, Kitchen and Observatory in slices A–I (Observatory first). Approved by Marcus with his answers recorded in it. Slices A–H merge automatically one after another. Next: slice A on `phase-4/calm`.

## 2026-12-07: Phase 3 extra: the outfit drawn on Marcus's figure

- **Try it on** now shows a plain mannequin (smooth head, no face or hair) wearing the outfit, above the swipe rows. It changes as he swipes. Shirts get collars and buttons, hoodies hoods, blazers lapels, coats come to the knee, jeans get stitching, sneakers white soles, and so on, all in the piece's colours.
- **Today's outfit card** in the Wardrobe has the mannequin large on the left (tap it for Try it on) with the outfit's photo squares stacked head to toe beside it, each with its layer and name.
- **Also shown** small on the Bridge's morning outfit card, and on each saved outfit. The photo squares stay.
- **How it looks:** a new section in the piece sheet (sleeves, neckline, fit, length, pattern, exact colour) with a live preview. It starts from the usual look for the kind; the Stylist suggests it when tagging a new photo. Plain drawing on the phone, no AI at view time (D20).
- **Later, maybe:** a bigger mannequin at the top of Try it on (Marcus: fine for now, 2026-12-07).
- Fix: Try it on now chooses the first piece in a row that can't be empty, so what's shown is what's logged.
- Server: `wardrobeitem.look` (migration 0035, checked on a copy of live); the Wardrobe screen sends `look_options`, `look_keys`, `look_defaults`. Phone: `OutfitFigure.swift`, additions in `PieceSheet.swift`, `OutfitCustomiser.swift`, `OutfitPickCard.swift`, `WardrobeRoomView.swift`.
- Tests: backend 410 pass (the known date failure); iPhone 79 pass. Checked in the simulator: several outfits on the figure, the small figures, and changing a piece's look.

## 2026-12-07: Phase 3 slice F (wishlist and gap finder) built. Phase 3 A–F done.

- **Gaps (rules, no AI):** once there are 5 accepted pieces, the Wardrobe lists what the closet is missing: no outer layer, nothing for the rain, under 3 warm tops, nothing light for hot days, no smart top or trousers, no dressy shoes, no shoes for the wet, under 2 bottoms. Each has "Add to wishlist" or "Not now" (hides it for 6 months). A gap goes away by itself once a piece fills it.
- **Wishlist:** add a piece with a link and a note (size, colour, where). Edit, remove, or "Got it", which opens the new-piece sheet with the name filled in (and the layer and rain-friendly, when it came from a gap). Links only open if they're real web links. No prices or buying.
- **Sasha knows:** the gaps and the wishlist are in the Stylist's chat context, so Sasha can mention them when asked.
- Server: `backend/app/wardrobe_gaps.py`, `wishlistitem` table (migration 0034, checked on a copy of live). `POST /api/v2/wardrobe/wishlist`, `PATCH …/wishlist/{id}`, `POST …/gaps/{key}/hide`; the Wardrobe screen has `wishlist` and `gaps`. Phone: `WishlistViews.swift`, additions in `WardrobeRoomView.swift`.
- Tests: backend 403 pass (the known date failure); iPhone 73 pass. Checked in the simulator: gaps, add from a gap, add with a link, Not now, Got it.

**Phase 3 is done apart from slice G**, which needs the paid account (WeatherKit, the real camera and cut-outs, the morning outfit notification). It's on `docs/needs-paid-account.md` with the phone-only checks. Next: Marcus ticks the Phase 3 checklist; then the next phase.

## 2026-12-07: Phase 3 slice E (try it on, wearing it, saved outfits) built

- **Wearing this:** one tap on today's pick (or an alternative, a saved outfit, or his own mix) logs it. The recent-wears rule uses it. A second log the same day replaces the first; both rows are kept.
- **Try it on (Change):** Marcus's figure with one row per layer (outer, top, bottom, one-piece, shoes). Swipe a row through every ready piece, best first; the ship checks the reason and warnings straight away ("Light for 7° while you're out"). Offline it says it can't check but still lets him wear or save. His figure uses a default look for now; the pieces are photo cards (real cut-outs wait for the real camera, paid list item 24).
- **Saved outfits:** name an outfit from Try it on. They're listed in the Wardrobe (rename, remove, wear today) and come first on days they fit: every piece ready, no warnings, and close to the best pick.
- **On the Bridge:** 5–11am, the Now card shows today's outfit with "Wearing this" and "Change" (opens the Wardrobe) once the Wardrobe is switched on. An event dressier than the day ("Anniversary dinner tonight: here's a look") joins the top three, so it's inside the suggestion budget; it goes once he taps Done or logs what he's wearing.
- Server: `outfits.py` (saved, wear, check, bridge_now, bridge_candidates), `outfit` table (migration 0033, checked on a copy of live). `POST /api/v2/wardrobe/wear`, `POST …/outfit/check`, `POST …/outfits`, `PATCH …/outfits/{id}`; the Bridge has an `outfit` key. Phone: `OutfitCustomiser.swift`, additions in `OutfitPickCard.swift`, `WardrobeRoomView.swift`, `BridgeView.swift`.
- Tests: backend 395 pass (the known date failure); iPhone 71 pass. Checked in the simulator: swiping, the live check, saving and wearing all reach the ship. The Bridge's morning card was only checked by tests (it was after midnight).

**Next:** slice F (wishlist and the gap finder) on `phase-3/wishlist`.

## 2026-12-07: Phase 3 slice D (the outfit engine) built

- **Today's outfit** in the Wardrobe, under the weather: a pick and two other ways to go ("A bit dressier", "More relaxed"…), each with a one-line reason and any warnings. After 7pm it's tomorrow's. Tap a piece to open it.
- **How it picks (no AI):** only accepted, ready-to-wear pieces. Warmth from the coldest feels-like while he's out (or the season with no forecast), an outer layer below 15° or when rain is likely, a rain-friendly layer and shoes past the rain threshold, dressiness from the day type and the dressiest event, comfort first on sick and low-energy days, clashing colours kept apart, recently worn pieces ranked lower. It names what's missing ("Missing: shoes").
- **How Sasha picks** (button on the card): the eight style rules, plus how dressy each event in the next two weeks and each calendar is. Sasha can propose a rule change in chat; it waits for approval (D19).
- Server: `backend/app/outfits.py`, `wearlog` and `stylerule` tables, `dress_level` on `eventrule` and `calendarrole` (migration 0032, checked on a copy of live). `GET /api/v2/wardrobe/style`, `PUT …/style/rules/{key}`, `PUT …/style/dress`. Phone: `OutfitPickCard.swift`, `StyleSheet.swift`, `OutfitModels.swift`.
- Tests: backend 15 new example-day tests; iPhone 68 pass. Checked in the simulator with a test closet and the live Melbourne forecast.

**Next:** slice E (customiser, "Wearing this", saved outfits, Bridge morning card) on `phase-3/wear`.

## 2026-12-06: Phase 3 slice C (Melbourne weather) built

- **Forecast on the ship:** the server fetches Melbourne's forecast from Open-Meteo at 5:30 each morning, and tops it up at most once an hour when a screen asks and it's over an hour old. Screens read the cache and never wait. Only the rough location (-37.81, 144.96) is sent.
- **What it gives:** high and low, the chance of rain (all day and while he's out, 7am–7pm), rain amount, wind, and the feels-like temperature heading out (7–9am), coming home (5–7pm) and the coldest while out. No forecast: the last one from up to 3 days ago, or the season, and it says which.
- **On the phone:** a weather card at the top of the Wardrobe. After 7pm it shows tomorrow, since that's what he'll dress for next.
- **For later rooms:** `GET /api/v2/weather` (the Bridge, the morning brief, Gym, Quarters).
- Server: `backend/app/weather.py`, `weathercache` table (migration 0031). Phone: `Core/Weather/Weather.swift`. Tests never touch the network (`STARSHIP_WEATHER=off` in tests, with a stand-in reply where needed); one real reply was checked by hand.
- Tests: backend 368 pass (the same 2 known date failures); iPhone 63 pass. Checked in the simulator against the real Melbourne forecast.

**Next:** slice D (the outfit engine, no AI) on `phase-3/outfits`.

## 2026-12-06: Phase 3 slice B (Sasha tags clothes from photos) built

- **In the background:** when a photo arrives without tags, Sasha fills in a name, layer, kind, colours, warmth, dressiness, comfort, rain and seasons. Never while Marcus waits: right after the photo arrives, and every 15 minutes for anything left over.
- **Home model first:** if the home model says it can read photos (Ollama "vision"), it's used. Otherwise one Claude call per piece, inside the existing caps. Tagging never uses the last 10 of the day's Claude calls (crew chat keeps them) and at most 20 pieces a day (`WARDROBE_TAGGING_DAILY_MAX`). Caps not raised. Decision D18.
- **Only a suggestion:** only empty fields are filled, and only with words from the Wardrobe's lists. The piece shows "Check tags"; Marcus taps it and hits **Accept** (after changing anything), or long-presses and picks "Accept the tags". Outfit picks (slice D) only use accepted pieces.
- **Gives up quietly:** no model, caps reached, or nothing usable leaves it "To tag". Three tries at most per piece.
- Server: `backend/app/wardrobe_tagging.py`, migration 0030 (three new columns on `wardrobeitem`). Phone: accept in `Rooms/Wardrobe/`.
- Tests: backend 358 pass (the same 2 known date failures); iPhone 60 pass. Checked in the simulator: a suggested piece shows Sasha's line and "Check tags", opens with Accept, and is confirmed on the ship. The preview server never calls a model, so the real tagging call is covered by tests with a stand-in Anthropic reply.

**Next:** slice C (Melbourne weather) on `phase-3/weather`.

## 2026-12-06: Phase 3 slice A (the closet) built

- **The Wardrobe opens:** the room switches on by itself the first time the server starts with this code, and Sasha (Stylist) is seated. A Wardrobe Marcus has switched off stays off. The carousel line reads "Add your first piece", then "N pieces" with what's in the wash and still to tag.
- **Adding clothes:** + in the room: choose a photo, take one (when there's a camera), or add without a photo. The phone shrinks each photo (1200 px JPEG) and sends it with the piece, so an offline add is one queued write and shows its photo straight away.
- **Tags by hand for now:** layer, kind, colours (up to 6), warmth, dressiness, comfort, rain, seasons, favourite, notes. A piece with layer, kind, warmth and dressiness is "tagged"; the rest show "To tag". AI tagging is slice B.
- **Looking after it:** long-press a piece for Ready / In the wash / Lent out / Needs repair, Favourite, or Remove. Remove only hides it ("Removed" list, Bring back). Filter by layer, ready only, colour or season.
- **Photos:** stored in `backend/media/wardrobe/` (preview: `backend/preview/media/`), never in the database, served to the app with the device token. A new photo gets a new file; old ones are kept. The nightly backup now copies new photo files into `backups/media/`. Decision D17.
- Server: `backend/app/wardrobe.py`, `backend/app/api/v2/wardrobe.py`, migration 0029. Phone: `Rooms/Wardrobe/`.
- Tests: backend 343 pass (the same 2 known date failures); iPhone 57 pass. Checked in the simulator on a fresh copy of the live data: add from a photo, tag it, wash and remove and bring back, an offline add that synced with its photo once the ship came back, and wide photos cropped to square tiles.

**Next:** slice B (AI tagging, once per piece, Marcus confirms) on `phase-3/tagging`.

## 2026-12-06: Phase 3 (Wardrobe) spec written

- `docs/phase-3.md`: the closet from photos, tagging once with the AI, Melbourne weather (Open-Meteo until WeatherKit), the outfit engine (no AI), the customiser view with "Wearing this", and the wishlist and gap finder. Slice G (WeatherKit, real camera, outfit notification) is on `docs/needs-paid-account.md`.
- Crew seats (PR #29) merged and live: Nova, Juno and Quinn are seated on the live ship. PR #28 closed as superseded.

**Next:** once Marcus approves the spec, slice A (closet catalogue) on branch `phase-3/closet`.

## 2026-12-06: Every room's crew member works the same way

- **Seats fill themselves:** each room that's on has its crew member, brought aboard automatically with a default name and job title. Today that adds Nova (Navigator), Juno (Opportunities Officer) and Quinn (Quartermaster) next to Eleanor and Clara. Switching a dimmed room on brings its member aboard. Nothing Marcus has named or styled is changed. Decision D16.
- **Same in every room:** the member's bubble floats in the bottom-right corner with their name; tap it to chat. The chat's **Customise** button opens their name and look. They're all on the Crew screen.
- **Extras stay:** Juno's picks card stays in the Shuttle as the Officer's extra; the old "Choose your Opportunities Officer" card is gone. The Bridge has no crew seat, so it no longer shows an empty one.
- Server: `backend/app/crew_seats.py` (run at startup and when a room is switched on). Phone: `RoomCrewButton` in `Core/Design/Components.swift`, used by `Rooms/RoomStage.swift` for every room.
- Tests: backend 331 pass (the same 2 known date failures); iPhone 57 pass. Checked in the simulator on a fresh copy of the live data: Nova in Navigation and Juno in the Shuttle, each bubble opens their chat, and Customise opens name and look.

## 2026-12-06: The Scout is now the Opportunities Officer; one list for paid-account work

- **New job title:** the Shuttle's crew member shows as "Opportunities Officer", to match the rest of the crew. Marcus still picks their name ("Choose your Opportunities Officer" card in the Shuttle). One already aboard as "Scout" takes the title the next time the Shuttle loads. The data underneath (seat `scout`) is unchanged. Decision D15.
- **`docs/needs-paid-account.md`:** every slice H and every check that needs the paid account or the real iPhone, across Phases 0–2, in one list to do together at the end. New items like that go there.
- Tests: backend 325 pass (the same 2 known date failures); iPhone 57 pass.

**Next:** Phase 2 is done apart from slice H, which is on the paid-account list. Marcus decides what comes next while the account is pending.

## 2026-12-06: Phase 2 slice G (paid work and freedom) built

- **How it's paid:** any project (and any one mission) can be hourly, fixed fee or commission, with a rate or fee and the income stream it pays into. Set it on the project screen ("How it's paid"), or a mission's long-press menu.
- **Timer:** "Start timer" on an hourly project or mission, or "Doing it" on the Bridge's Now card when that mission is paid hourly. A bar at the top shows the clock with Stop. It runs on the phone, so it works offline. Starting a new one stops the old one.
- **Add hours afterwards:** "Add hours" → tap 30 min / 1h / 1h 30 / 2h / 3h / 4h and it's saved (or pick a time and date). Remove from the Vault's Paid work list (long press).
- **Invoice drafts by rule:** "Make invoice draft" turns unbilled hours into a draft at the rate. After 14 days unbilled, the Bridge offers "Bill <project>"; Done makes the draft. Marcus checks and sends invoices himself.
- **Commissions:** set the fee, then add the deposit and milestones; each is an invoice draft. The Vault shows paid / planned / not yet planned. A milestone due within 3 days comes up on the Bridge as "Send invoice: …".
- **Freedom:** outside income (3-month average) against the $6,000 target, with stars at 25/50/75/100% and a celebration the first time each is reached. Add savings for the runway (savings ÷ monthly expenses). In the Vault ("Change" sets target, savings and expenses) and as a card on the Bridge, replacing the old income goal there.
- Server: `backend/app/paid_work.py`, `backend/app/api/v2/work.py`; migration 0028. Phone: `ios/Starship/Rooms/Vault/PaidWorkModels.swift`, `PaidWorkViews.swift`, plus the project screen and Bridge. Decision D14.
- Tests: backend 324 pass (the same 2 known date failures); iPhone 57 pass. Checked in the simulator on a copy of the live data: set Bravado Score to $65/hour, ran the timer, added an hour in two taps, Done on "Bill Bravado Score" made a $195 draft, set savings and saw a 5-month runway.

**Next:** slice H, which needs the paid developer account and Marcus's go-ahead.

## 2026-12-06: Phase 2 slice F (Vault) built

- **The Vault room** opens from the carousel: this month's outside income with a 3-month average, open invoices, income streams, money in, and the tax set-aside.
- **Income streams Marcus can change on the phone** ("Change"): add, rename, reorder by dragging, fill in expected a month and an hourly rate, pause, remove, bring back. Starting streams: Day Job (salary, linked to BRX), Aspect Visuals (hourly), Freelance (commission), Flammington Studios, Games and creative earnings. No amounts are set; Marcus adds them.
- **Payments:** "Log a payment" against any stream except the Day Job (its salary isn't logged; the Vault uses the monthly amount). Edit or remove later.
- **Invoices:** new → sent → due soon → overdue → paid (or cancelled). "It's been paid" logs the payment; "Mark unpaid" takes it back out. Overdue invoices come up on the Bridge as "Chase: …" at most once a week each, with a Chased button.
- **Tax set-aside:** pick a percentage; the Vault shows how much to put aside from outside income since 1 July, and on each payment and invoice.
- No Quartermaster crew member yet; the chat button shows only once one exists.
- Server: `backend/app/vault.py`, `backend/app/api/v2/vault.py`; migration 0027. Phone: `ios/Starship/Rooms/Vault/`. Decision D13.
- Tests: backend 316 pass (the same 2 known date failures); iPhone 53 pass. Checked in the simulator on a copy of the live data: filled in a stream, logged a payment, set tax at 30%, made an invoice, saw the chase on the Bridge, marked it paid.

**Next:** slice G (paid hours and timer, commissions, invoice drafts from hours, freedom milestones, savings and runway) on branch `phase-2/vault-g`.

## 2026-12-06: Phase 2 slice E (Comms) built

- **Comms is switched on** in the carousel, with Clara in it. The room shows: what's planned (Today / by date / no date yet / posted lately), the ideas waiting, each channel's pace ("1 of 2 this week"), and "Be seen", which lists open events and opportunities worth showing up to. A Personal / Studios switch filters it.
- **Channels Marcus can change on the phone** (the antenna button): add, rename, reorder by dragging, set how often, pause, or remove. Removing hides a channel; its posts keep their history and "Bring back" restores it. Starting channels: Instagram (2 a week), YouTube (monthly), Marcus Galic blog (monthly), Flammington Studios blog (monthly, business).
- **Ideas → posts:** "+" adds an idea; "Post-worthy" also sits on a Studio project, a mission, and inbox items. "Plan" picks one or more channels (linked copies, "also on YouTube") and an optional date. A post steps Idea → Drafting → Ready → Posted. Clara can write a caption (home model or Claude within the caps); Edit, Copy, Share, Rewrite. The app never posts anything.
- **Content session:** at most once a week, if 2+ ideas are waiting, the daily tidy-up proposes a 2-hour "Content session" on a free creative day in the next week (approval-gated, like other proposed blocks).
- **Crew:** a new `suggest_content_idea` tool, so any crew member can propose an idea; it lands only after Marcus approves the card. Clara's chat sees the Comms state.
- Server: `backend/app/comms.py`, `backend/app/api/v2/comms.py`; migration 0026 adds `contentchannel` and `contentpost`. Phone: `ios/Starship/Rooms/Comms/`.
- Tests: backend 318 pass (the same 2 known date failures); iPhone 49 pass. Checked in the simulator on a copy of the live data: planned an idea for Instagram and YouTube, the home model wrote a caption, ticked it posted, removed and brought back YouTube, added a channel.

**Next:** slice F (Vault: income streams, invoices, tax set-aside) on branch `phase-2/vault`.

## 2026-12-06: The whole crew on the Crew screen, and renaming from the look screen

- **Crew screen:** the top card ("The crew") now shows every crew member, the Scout included, with name and role, in a grid that wraps however many there are. Tap one to open their name and look.
- **Rename from the look screen:** the name sits under the face; change it and Save. It shows at once everywhere on the phone and reaches the ship when it can (works offline). The Scout's "…" menu now says "Name and look" and goes there; the "Name your Scout" sheet is only for bringing the Scout aboard.
- Server: `PUT /api/v2/crew/{id}/name` in `backend/app/api/v2/crew.py`. No schema change.
- Tests: backend 301 pass (the same 2 known date failures); iPhone 46 pass. Checked in the simulator on a copy of the live data.

**Next:** slice E (Comms, with channels Marcus can add, change and hide) on branch `phase-2/comms`.

## 2026-12-06: Phase 2 slice D (the Scout) built

- **The Scout:** a new crew member in the Shuttle seat. Marcus names them ("Name your Scout" card in the Shuttle) and picks a look (tap their face). They stand in the Shuttle room, chat like the rest of the crew, and can be renamed. Only ever one Scout.
- **Ranking (plain rules):** anchor income first (financial score 4 or 5 out of 5), then fit, then least effort. The Shuttle's top card shows the Scout's five picks with a one-line reason, and the room's "Top:" line uses the same order.
- **Weekly, quiet:** on Sunday the Bridge may show "<name>'s picks are in". On other days only something closing before next Sunday comes up, and only through the Bridge's normal budget.
- **Shortlist / park by chat:** the Scout can propose "Shortlist X" or "Park X, look again 1 Mar"; nothing moves until Marcus approves the card. Checked end to end on a copy of the live data with the home model.
- Also: an empty crew chat now shows the crew member's name as its title (it said "Crew").
- No schema change: the Scout is a `crewmember` row (seat `scout`, home room `shuttle`) and the Shuttle room's `crew_member_id` points at it.
- Server: `backend/app/scout.py`, `backend/app/api/v2/scout.py`, `move_opportunity` in `backend/app/crew_actions.py`. Phone: `ios/Starship/Rooms/Shuttle/ScoutCard.swift`, `ScoutModels.swift`.
- Tests: backend 300 pass (the same 2 known date failures); iPhone 46 pass.

**Next:** slice E (Comms, with channels Marcus can add, change and hide) on branch `phase-2/comms`.

## 2026-12-06: Phase 2 slice C (drafts and the bio library) built

- **Bio library on the phone** (the book button in the Shuttle): name, short bio, skills, projects and ventures, and how you sound, which is the same profile the web app edits. Plus past credits: add, edit, or hide one from pitches with the eye button (it's kept, just left out of drafts).
- **Drafts on each opportunity:** "Write a pitch" / "Write a cover letter" asks the crew (Claude within the caps, or the home model), then Edit, Copy, Share or Rewrite (asks before replacing). "Write it myself" opens an empty editor. Edits save offline. Writing a draft moves something Found or Shortlisted to Drafting. Nothing is ever sent by the app.
- The draft writer now writes as Marcus, to the people running the opportunity (a test draft had opened "Hi Marcus"). This also improves drafts from the web app.
- Server: `backend/app/bio.py`, `backend/app/api/v2/bio.py`, draft routes in `backend/app/api/v2/shuttle.py`; migration 0025 adds `credit.client_id`. Phone: `ios/Starship/Rooms/Shuttle/BioView.swift`, `BioModels.swift`.
- Tests: backend 293 pass (the same 2 known date failures); iPhone 44 pass. Checked in the simulator on a copy of the live data: added a credit and hid it, the home model wrote a real pitch, wrote a cover letter by hand, both saved.

**Next:** slice D (the Scout) on branch `phase-2/scout`.

## 2026-12-06: Phase 2 slice B (the contact book) built

- **Contacts on the phone:** opened from the Shuttle (the people button). A list with search, each person's role, organisation and when you were last in touch; add by hand, or bring people in from the iPhone's Contacts with Apple's picker (only the people picked are shared, no Contacts permission; bringing the same person in twice saves them once). Nothing is written back to Apple Contacts.
- **One person:** kind (client, collaborator, press, peer, other), email, links, notes, an "In touch today" button, and their opportunities. Edit sends only what changed.
- **Who's it with?** on each opportunity links a contact (or changes / clears it). Search hits for contacts now open them.
- Server: `backend/app/contacts.py`, `backend/app/api/v2/contacts.py`; migration 0024 adds `contact.client_id`. Phone: `ios/Starship/Contacts/`.
- Tests: backend 290 pass (the same 2 known date failures); iPhone 40 pass. Checked in the simulator: brought in two people from Contacts, marked one in touch, linked her to an opportunity.

**Next:** slice C (drafts and the bio library) on branch `phase-2/drafts`.

## 2026-12-06: Phase 2 slice A (the Shuttle pipeline) built

- Marcus approved the Phase 2 plan (PR #17 merged) and pre-approved merging slices A–G himself. Telegram is retired (decision D12).
- **Shuttle on the phone:** the pipeline by stage under the design's names (Found, Shortlisted, Drafting, Sent, Follow-up, Won, Lost, Parked, Closed), each opportunity in full with its next step as one big button, won (with the amount) / didn't happen / park until a date / bring it back, and adding one by hand or filling it in from a link (AI, within the caps; nothing saved until Marcus adds it). Every change shows at once and works offline.
- **Follow-up rule (no AI):** a week after Sent (or the last follow-up) with no change, "Follow up: …" joins the Bridge's top three, scored and budgeted like everything else. "Followed up" on it restarts the week.
- Search hits for opportunities now open them. The carousel's Shuttle display uses the new stage names.
- Server: `backend/app/shuttle.py`, `backend/app/api/v2/shuttle.py`; migration 0023 adds `opportunity.client_id`. Phone: `ios/Starship/Rooms/Shuttle/`.
- Tests: backend 287 pass (the same 2 known date failures); iPhone 35 pass. Checked in the simulator on a copy of the live data: shortlist → drafting → sent → won, adding one, the board and carousel.

**Next:** slice B (the contact book) on branch `phase-2/contacts`.

## 2026-12-06: Phase 2 spec written

- Phase 1 slices A–G are merged and live; slice H waits for the paid developer account (the Apple ID name change is still pending).
- Marcus asked to keep building meanwhile. Wrote `docs/phase-2.md` (Shuttle, Comms and Vault), split into slices A–H. Everything except H can be built and checked in the simulator.

**Next:** Marcus approves the Phase 2 spec. Then slice A (the Shuttle pipeline) on branch `phase-2/shuttle`.

## 2026-12-06: Phase 1 slice G (crew look) built

- Slice F merged (PR #15) after a live backup. The four habit and routine tables are live and empty; other row counts match the backup.
- No schema change: looks are saved in the existing `crewmember.avatar_spec` column.
- `PUT /api/v2/crew/{id}/look` with `{spec}` saves a look. The ship keeps only the known parts (skin, face, hair, hair colour, eyes, brows, eyewear, facial hair, headwear, collar, top colour, background) and refuses anything that isn't a short option name. Setting the same look twice is harmless. `GET /api/v2/crew` now carries each member's `avatar_spec`, as rooms already did.
- iPhone: a layered vector bust drawn in code (`Crew/Avatar/`), with colours in `Core/Design/AvatarStyle.swift`.
  - It has four expressions: neutral, happy, focused and surprised.
  - A crew member with no saved look gets a steady default worked out from their id.
  - Busts replace the initial bubbles everywhere: crew list, chats and room notes.
  - Each crew member stands at their spot in their room, smiling when they have a note.
- Avatar builder: from "Looks" at the top of the Crew screen, or the brush in a crew chat. It has a live preview, an expression picker, a part picker with little previews or swatches, and Randomise. Save shows the look at once everywhere and queues it for the ship, so it works offline.
- Checked in the simulator against the preview copy: default looks in the Studio and the crew list; randomise, pick a hair style, save; the look reached the ship and shows in the room. Fixed two drawing glitches found there: neighbouring crew got look-alike defaults, and the happy eyes painted over beards.
- Tests: backend 280 pass (only the 2 known failures); iOS 31 pass.

**Next:** slice H, which needs the paid developer account: install on Marcus's iPhone, push notifications through Apple and Apple Reminders sync. Marcus approves each of those pull requests himself.

## 2026-12-06: Phase 1 slice F (search, habits and routines) built

- Slice E merged (PR #14) after a live backup.
- Habits and routines: four new tables (migration 0022, additive; see `docs/data-model.md`). Rules only in `backend/app/habits.py`: when each is due, whether it fits the current part of the day, and streaks (daily; weekdays skip weekends; "x a week" counts whole weeks).
- Routes in `backend/app/api/v2/habits.py`:
  - `GET /api/v2/habits`: every active habit and routine, with today's state and the last 7 days
  - `POST /api/v2/habits`, `PATCH /api/v2/habits/{id}`, `PUT /api/v2/habits/{id}/days/{date}` (`{done}`)
  - `POST /api/v2/routines`, `PATCH /api/v2/routines/{id}`, `PUT /api/v2/routines/{id}/days/{date}` (`{done, minutes}`)
  - Adds carry the phone's `client_id`; a tick sets a day to done or not done. Both are safe to resend.
  - `GET /api/v2/search?q=`: the web search plus calendar events, habits and routines, grouped, each with where to open it on the phone.
- The Bridge gets `habits`: habits for this part of the day (none while asleep or in quiet hours), how many are left later today, and the routine to run now.
- iPhone: a search button on the Bridge; a Habits screen (tick, see the week, add, edit, put away); a routine player (one step at a time with a countdown, then logs the run); a habits card on the Bridge, or a small "Habits and routines" link when nothing fits now. All changes show at once, are cached and queued.
- Checked in the simulator against the preview copy: search for "bravado", add a habit and tick it, add and edit a routine, run it to the end, then tick and untick on the Bridge (quiet hours moved in the preview copy only).
- Tests: backend 277 pass (only the 2 known failures); iOS 27 pass.

**Next:** slice G (avatar builder; crew shown in their rooms).

## 2026-12-06: Phase 1 slice E (Studio) built

- Slice D merged (PR #13) after a live backup. No schema change.
- Slice E: `backend/app/studio.py` (rules only) and routes in `backend/app/api/v2/studio.py`:
  - `GET /api/v2/projects/{id}`: progress, deadline, key info, next actions, missions with their steps
  - `POST /api/v2/projects/{id}/missions` and `POST /api/v2/missions/{id}/steps`: carry the phone's `client_id`, so a resent add is saved once
  - `PATCH /api/v2/missions/{id}` (title, status, due date) and `PATCH /api/v2/steps/{id}` (title, done). Ticking a step starts its mission, as on the web.
  - `PUT /api/v2/projects/{id}/missions/order` and `PUT /api/v2/missions/{id}/steps/order`
  - `GET /api/v2/studio/nudge`. The Studio room also carries `nudge`.
- Mission order: new `projecttask.position` column (migration 0021, additive). Every list (web, quests, the planner) now sorts by it first. It starts at 0, so nothing moves until Marcus reorders on the phone. The planner follows his order for missions with no due date.
- "Nothing scheduled today": on a day off or deep-work day, outside quiet hours, with no studio block or project event left today, the Studio room suggests the hero quest's next step and shows free time.
- iPhone: quests and missions in the Studio open a project screen. Add missions and steps, tick them, edit a mission (title, status, due date, rename and reorder steps), and reorder missions. Every change shows at once, is saved to the cache and is queued, so it all works offline. A mission added offline says "waiting to sync" and takes steps once it reaches the ship.
- Checked in the simulator against the preview copy: project screen, add and tick a step, reorder missions, tick a mission, set a due date, add a mission offline that synced once after re-pairing, and the "Nothing scheduled" card (quiet hours moved in the preview copy only).
- Tests: backend 268 pass (only the 2 known failures); iOS 24 pass.

**Next:** slice F (search, habits and routines).

## 2026-12-06: Phase 1 slice D (Navigation) built

- Slice C merged (PR #12) after a live backup. The live `chatmessage` and `teamchatmessage` tables gained `client_id`; row counts were unchanged (127 and 94).
- Slice D: `backend/app/navigation.py` (rules only) builds the calendar for any run of 1–42 days. Each day has its type, its shaded parts (day and week views only), events with room, track and project, and suggested blocks. Approved blocks already show as events, so they aren't listed twice.
- Routes in `backend/app/api/v2/navigation.py`:
  - `GET /api/v2/navigation?start&days`
  - `GET /api/v2/events/{id}` (prep notes)
  - `POST /api/v2/blocks/{id}/accept` and `/skip`, both safe to resend
  - `PATCH /api/v2/blocks/{id}` (move; keeps the block's length and refuses clashes)
  - `POST /api/v2/blocks/plan` (the existing rules planner)
- Accepting a block uses the web app's own route, so it is written to Apple Calendar the same way. No schema changes.
- iPhone: the Navigation room opens a Day / Week / Month calendar.
  - Week is the next seven days, so a Sunday isn't all in the past.
  - Day is a timeline with work, commute, evening and sleep shaded, and overlapping events side by side.
  - Month is a grid with track dots and days off tinted.
  - Suggested blocks are faded and dashed. Accept, Move (date and time picker) or Skip; all are queued offline.
  - Event detail shows the room and track, the project, and "before you go" notes.
  - If the ship refuses a queued change (e.g. iCloud says no), a warning card now says why. Before, it vanished silently.
- Checked in the simulator against the preview copy: real calendar in all three views, Suggest made 4 blocks, skip, move, accept refused in preview with the message shown, event detail.
- Tests: backend 259 pass (only the 2 known failures); iOS 19 pass.

## 2026-12-06: Phase 1 slice C (crew chat on the phone) built

- Slice B merged (PR #11) after a live backup.
- Slice C: the crew chat routes are in `backend/app/api/v2/crew.py` and reuse the web app's chat code. `GET /api/v2/crew`, `GET`/`POST /api/v2/chat/{main|member id}`, `POST /api/v2/chat/{key}/approvals/{id}`. `backend/app/crew_view.py` turns a proposed change into a plain card ("Change Bravado Score · Date → Sun 20 Dec") and gives each room its latest crew note (a nudge from the last 24 h, otherwise today's briefing).
- New column `client_id` on `chatmessage` and `teamchatmessage` (migration 0020, additive). A resent message is answered once, including while the first send is still waiting on the model.
- iPhone: a crew button in the carousel header opens the crew list (Everyone plus each member, with unread counts). A chat shows messages, approval cards with Approve / Decline, and "… is replying". Messages typed offline queue and send later. Crew faces on the Bridge and room headers open their chat. Rooms show the crew member's latest note as a speech bubble.
- Checked in the simulator against the preview copy: the list, Eleanor's history and approval cards, and a sent message answered by the local model (Claude is off in preview).
- Tests: backend 252 pass (only the 2 known failures); iOS 15 pass.

## 2026-12-06: Phase 1 slice B (the Bridge in full) built

- Marcus said to merge slices A–G himself as each passes ("Automatically merge and continue on for steps A-G"). Slice A merged (PR #10) after a live backup.
- **Tailscale was found stopped on the Mac mini** (2026-12-06, about 1:45 am). Marcus told; not changed by Claude.
- Slice B: `backend/app/bridge_plan.py` (rules only) gives a top three scored by track level, urgency and past answers; up next; the morning brief; and the quick-capture inbox with room guessing. Routes in `backend/app/api/v2/plan.py`: `/api/v2/inbox` (GET, POST, PATCH, `/mission`) and `/api/v2/suggestions/answer`. New tables `inboxitem`, `suggestionfeedback` (migration 0019, additive).
- iPhone: capture bar at the top of the Bridge (queued offline, shows "waiting to send"), top three with Done/Later/Skip, up next, inbox with tick / move to room / make it a mission, morning brief (folds after midday), goals open their room.

## 2026-12-06: Phase 1 slice A (context engine) built

- Marcus approved the Phase 1 plan (PR Mattcus/starship#9 merged; live folder pulled and restarted).
- Branch `phase-1/context`: `backend/app/day_context.py` works out the day type, the part of the day and which tracks may speak, by rules only. `GET /api/v2/context`, `PUT /api/v2/context/override`; the Bridge and carousel responses carry `context`. A "not working today" style override also stops the Now card saying "At work".
- New table `dayoverride` and column `schedulesettings.commute_minutes` (migration 0018; the server's startup adds them too). Additive only. **Back up the live database before merging.**
- iPhone app: a day card at the top of the Bridge (day type, reason, current segment, three track meters, one-tap override chips, queued so it works offline). The carousel header shows the day type.
- Checked against the real calendar snapshot: weekdays are office days, Wednesdays work from home, "Marcus Off Work" Thursdays are days off, family parties are family days.
- Tests: 26 new backend tests pass (only the 2 known date-dependent failures elsewhere); 8 iOS tests pass.

**Next:** Marcus reviews and approves the slice A pull request. Then slice B (the Bridge in full).

## 2026-12-05: Carousel redesign merged; Phase 1 spec written

- Merged PR Mattcus/starship#7 (sleek ship carousel: enclosed rooms, drawn furniture, a still info display per room) and #8 (tapping a room zooms into it, with the room behind its information). Live service restarted; it answers on the web, the API and Tailscale.
- Marcus wants to keep building while the paid developer account is pending. Wrote `docs/phase-1.md`, split into slices A–H. Everything except H (install, push, Reminders on the phone) can be built and checked in the simulator.

**Next:** Marcus approves the Phase 1 spec. Then slice A (context engine) on branch `phase-1/context`.

## 2026-12-05: iPhone install on hold until the paid developer account

- Marcus signed into Xcode and picked his team (`P82J7C59P8`). The Release build signs fine and points at the Tailscale address.
- Installing failed: the free team has reached its iPhone limit. Its profile already holds 5 devices: Marcus's iPad (added today) and 4 old devices from when the account was used about 10 years ago. A free team can't see or remove them.
- The Apple ID still carries his dad's name (from when it was set up); Marcus has asked Apple to change it.
- **Decision:** wait for the paid Apple Developer Program on Marcus's own Apple ID, after the name change. No throwaway Apple ID.
- Developer Mode is already on on his iPhone 17 Pro Max.

**Next (Marcus):** name change goes through → enrol in the paid program → tell Claude. **Then (Claude):** switch the app to the paid team (change the bundle id if Apple won't move `com.flammington.starship` across), build Release, install on the iPhone, Marcus pairs and ticks the checklist in `docs/phase-0.md`.

## 2026-12-05: Phase 0 section C (iPhone app) merged; server live

- Marcus approved; PR Mattcus/starship#3 merged to `main`.
- Backup first: `starship-before-phase0-ios-20261205-121515.db` (integrity ok; 7 projects, 87 tasks, 271 events, 13 rooms).
- Live folder pulled `main` and the service restarted. Counts unchanged; web app and Tailscale address answer; `/api/v2` refuses requests without a token.

**Next (section D, needs Marcus):** sign into Xcode with his Apple ID and pick his Personal Team on the Starship target. Then install the Release build on his iPhone (it points at the Tailscale address), pair with the app password, and tick the acceptance checklist in `docs/phase-0.md`.

## 2026-12-05: Phase 0 section C (iPhone app) in review

**Done (Claude Code, branch `phase-0/ios`):** items 10–18 of `docs/phase-0.md`.
- Xcode project `ios/Starship.xcodeproj` (SwiftUI, iOS 26, bundle `com.flammington.starship`, no third-party packages). Debug builds talk to the preview server on `127.0.0.1:8090`; release builds to the Tailscale address.
- Pairing with the app password → device token in the Keychain; Face ID (or passcode) on every open and after 5 minutes away. Settings lists paired devices with revoke.
- Carousel of rooms with momentum and snapping, placeholder dioramas, crew bubbles and glances. Arrange sheet (slider button or long-press): reorder, on / dimmed / off, rename; saved to the server.
- Bridge and room screens from `/api/v2`; module cards reorder on the phone. Missions tick offline and sync later.
- Every screen opens from the SwiftData cache with an "Updated" stamp and a calm offline banner.
- Checked in the simulator against a read-only snapshot of the live data: pairing, carousel, Studio, arranging rooms, the Bridge, offline tick then sync. iOS tests pass (3); backend tests 200 pass, the same 2 date-dependent failures as `main`.
- `preview.sh` can now copy from any database (`STARSHIP_SOURCE_DB`) and opens it read-only.

**Not done yet:** installing on Marcus's iPhone. Xcode has no signing team yet: Marcus signs in with his Apple ID (Xcode → Settings → Accounts) and picks his Personal Team under the Starship target's Signing & Capabilities. The free team means reinstalling every 7 days.

**Next:** Marcus reviews the pull request. Then section D: merge, restart the live service, install the release build on his phone, and he ticks the acceptance checklist.

## 2026-12-05: Phase 0 section B (server) merged and live

- Marcus approved the dry-run counts and D11; PR Mattcus/starship#2 merged to `main`.
- Live folder pulled `main` and the service restarted cleanly: 13 rooms seeded, Eleanor/Clara/Maya seated.
- Backups before each step: `starship-before-phase0-restart-20261205-115505.db` and `starship-before-room-backfill-20261205-115513.db`.
- Backfill applied to the live database. Counts matched the dry run exactly. Every table's row count matches the pre-migration backup; project and task titles and statuses are identical.

**Next:** Phase 0 section C (iPhone app) on branch `phase-0/ios`.

## 2026-12-05: Phase 0 section B (server) in review

**Done (Claude Code, branch `phase-0/server`):**
- Live database backed up before any change: `~/Documents/FLAMMINGTON STARSHIP/backend/backups/starship-before-phase0-server-20261205-114611.db` (integrity check ok; named so the nightly 14-backup rotation won't delete it). Counts at backup: 7 projects, 87 tasks, 271 calendar events, 126 chat messages, 94 team chat messages, 317 nudges.
- Shared fields, `room` and `device` tables, crew seats (migration `0017_rooms_and_tracks`; the live server also adds them itself on startup, as it always has: the live database has never used Alembic).
- Room/track backfill script `backend/scripts/backfill_rooms.py` with `--dry-run` (runs on a temporary copy, never touches the file it is given). Dry run on the backup shown to Marcus; **not applied anywhere yet.**
- `/api/v2`: device pairing + Bearer tokens, carousel, bridge, rooms (GET/PATCH), tick a mission. Tests in `backend/tests/test_v2.py`.
- Two existing tests fail on `main` too (date-dependent: `test_scheduler_generates_deduplicated_reminders_with_daily_limit` on Fridays, and `test_the_example_update_end_to_end`). Not caused by this branch.

**Next:** Marcus reviews the pull request and the dry-run counts. After merge: restart the live service, then run the backfill for real on the live database (after a fresh backup). Then section C (iPhone app) on `phase-0/ios`.

## 2026-12-05: handoff from Claude chat to Claude Code

**Done (in Claude chat):**
- Master design doc written with Marcus: `docs/design.md` (copy of the claude.ai doc as of 2026-12-04; the claude.ai version stays the live one Marcus edits).
- Existing Starship inspected: FastAPI + SQLModel + SQLite server, React PWA, running from `~/Documents/FLAMMINGTON STARSHIP` on the Mac mini via the menu bar service. Data in `backend/starship.db` with nightly backups in `backend/backups/`. Git history checked: no secrets ever committed.
- Repo pushed to GitHub (`Mattcus/starship`). Specs added: `CLAUDE.md`, `docs/decisions.md`, `docs/data-model.md`, `docs/phase-0.md`.
- Decisions made: extend the existing server (D2); crew seats confirmed (D9).

**Not started (at handoff):** all of Phase 0 sections B (server) and C (iPhone app).

**Next:** Phase 0 section B on branch `phase-0/server`. Back up the database, show Marcus the room/track dry-run counts before applying, open a pull request. Then section C.

**Marcus's setup:**
- iPhone 17 Pro Max. Xcode and Claude Code installed on the Mac mini.
- Apple Developer Program: **not paid yet**. Use the free Personal Team for Phase 0: no push notifications, iCloud or TestFlight, and the app needs reinstalling from Xcode every 7 days. Pay before Phase 1 (APNs).
- Tailscale, Ollama (PC + Mac) and the Claude API key are already set up for the existing server.
- Development clone: `~/Developer/starship`. Live folder: `~/Documents/FLAMMINGTON STARSHIP`. Don't edit the live folder; it only pulls `main`.

**Working with Marcus:** plain English, short updates, no jargon dumps. He gets overwhelmed by noise: give him one clear next step at a time.
