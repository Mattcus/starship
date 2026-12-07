# Phase 5 — Quarters, Rec Room and Library: "home, downtime and getting better at things"

**Status: approved by Marcus on 2026-12-07** (answers at the end). Slices A–I merge automatically, one after another; slice J waits for the paid account.

**Goal:** the last three rooms. The Quarters holds home, family and life admin in separate sections so none of it is overwhelming, with Steward Hugo. The Rec Room keeps what he's watching, playing and reading, and picks something for the time he has, with Rec Officer Kit. The Library levels up skills from things the app can actually see, with Librarian Iris. Then goal rewards across every room. As before, plain rules run the day; AI helps with setup and chat only.

**Built while we wait for the paid developer account.** Everything is built and checked in the simulator against the preview server. Anything that needs the paid account or the real phone goes on `docs/needs-paid-account.md` (slice J). Each slice is its own branch and pull request.

**Already there (reuse, don't rebuild):**
- the Quarters, Rec Room and Library rooms in the carousel (dimmed); switching one on seats its crew member (D16);
- contacts (Phase 2), with Apple's Contacts picker; goals and quests on the Bridge; habits and routines (Phase 1F); the Vault's savings and freedom number; free slots and ghost blocks in Navigation; the weather; the Stylist's outfit picks (Phase 3); the Kitchen's grocery list (Phase 4); check-ins and energy (Phase 4); the suggestion budget, approvals and the Claude caps.

**Out of scope:**
- his wife's own account (the records are shaped for it; she isn't added yet);
- Siri, widgets, the Mac app and the Starship cutover (Phase 6);
- packing lists for one-off events (parking lot);
- final diorama art.

## Slices, in build order

### A. Quarters: life admin and the pressing list (no AI) — built 2026-12-07 (D30)
1. **Life admin:** renewals (car rego, insurance, licence, passports) with due dates and how far ahead to warn; medical and dental appointments; enrolments; a list of important documents (what and where it's kept, never the document itself unless he adds a photo).
2. **The pressing list:** anything due soon or overdue from the Quarters, in one list. The top item can take a Bridge slot, inside the suggestion budget.

### B. Quarters: home — built 2026-12-07 (D31)
3. **Maintenance schedule:** repeating jobs (bin night, mowing, filters, gutters, smoke alarms) with "done" that rolls the next date on. Bin night can show on the Bridge the evening before.
4. **Projects and wishlist:** renovation and furniture projects with a few steps each, and a wishlist with prices (can feed a Vault savings goal).
5. **Warranties and manuals:** item, where bought, warranty end, and a photo or link.
6. **Shopping:** one shared list for the house that includes the Kitchen's grocery list (the Kitchen's lines show under "Groceries").

### C. Quarters: family and friends — built 2026-12-07 (D32)
7. **People** from the contact book (Phase 2), marked as family or friend, with a **catch-up rhythm** (say, every 3 weeks for his brother). When it's been too long, a gentle nudge, inside the budget.
8. **Key dates:** birthdays and anniversaries (from Contacts if they're there, or typed), with gift ideas kept per person and a reminder ahead of time.
9. **Get-togethers:** a simple log of family dinners and catch-ups ("In touch today" counts), and event planning: guest list and who's bringing what.

### D. Quarters: his wife — built 2026-12-07 (D33)
10. **Date nights:** a rhythm he sets, a gentle nudge when it's been a while, and ideas that fit a free evening and the weather.
11. **Her wishlist memory:** things she mentions, kept for birthdays, anniversaries and holidays, with a reminder ahead of each.
12. **A break day for her:** a reminder to plan one, which becomes a ghost block he confirms.

### E. Quarters: kids — built 2026-12-07 (D34)
13. **A profile per child** (one today; adding another is one tap): routines (morning, bedtime, using Phase 1 routines), milestones with dates, appointments, kinder and school info, enrolments.
14. **Activity ideas** from a list he keeps (indoor, outdoor, cost), picked by plain rules for the weather and the free time.

### F. Quarters: trips — built 2026-12-07 (D35)
15. **A trip is a goal:** dates, a savings target linked to the Vault, and a booking checklist (flights, stay, transport, activities, insurance).
16. **Packing list** from a template, plus outfits from the Stylist for the trip's forecast once it's within range.
17. **Itinerary:** dated items that go to Navigation as ghost blocks he confirms.

### G. Rec Room — built 2026-12-07 (D36)
18. **Watch / play / read list:** shows, films, games, books and podcasts, added by hand (title, kind, length or episodes).
19. **Now playing** with progress (season and episode, percent, chapter), **Up next**, and **history** of what he's finished.
20. **"I've got 45 minutes":** plain rules pick from the list by length, his energy (latest check-in) and time of day.
21. **Release tracker:** new films, TV seasons and games he'd be interested in, and recommendations of existing ones he might like. Films and TV from TMDB, games from RAWG, both free with a key **Marcus makes himself** (put in `.env`; until then the tracker says what's missing and everything else works). Only titles and ids are sent, never anything about him. "Interested in" comes from his own list: what he's finished and rated, and the genres and people in them, by plain rules; new matches are checked once a day and land in a "Coming up" and "You might like" shelf. Kit can talk about them in chat. Add to list or "Not for me" (remembered).

### H. Library — built 2026-12-07 (D37)
22. **Skills tree:** add any skill; each has levels 1–10.
23. **Level checklists:** when he adds a skill, Iris writes a short, concrete checklist for each level in one Claude call (inside the caps), shown as an approval card. Ticking the checklist levels the skill up; the app never guesses.
24. **Practice time:** logged by hand, plus Studio work blocks tagged with the skill. **Learning list:** courses, books and tutorials with progress. Practice suggestions go into free slots as ghost blocks.

### I. Goal rewards across every room — built 2026-12-07 (D38)
25. **Trophy room:** a dedicated place (opened from the Bridge) with special badges and trophies for finished goals, quests, streaks and milestones in every room. Plain rules award them; each says what it was for and when.
26. **Room furniture and decorations:** finishing goals unlocks pieces for the room dioramas (a plant for the Observatory, a new rack for the Gym). He places or hides them.
27. **Crew avatar parts:** hats, jackets, accessories for the crew, unlocked the same way and fitted in the crew editor.
28. **Real treats (optional, off by default):** he can set his own ("finish the EP → new headphones"); the Vault shows whether it fits the budget. Never bought for him.

### J. Needs the paid developer account or the real phone — on `docs/needs-paid-account.md`, waiting
29. Notifications with buttons for bin night, renewals, birthdays and catch-ups.
30. Reminders sync for chores and life admin, and the share sheet into the Rec Room ("add this show").
31. Taking document and warranty photos with the real camera.

## Data changes (all additive)
- New tables, roughly: `adminitem` (renewals, appointments, documents), `homejob`, `homeproject`, `wishitem` (his and hers, by owner), `warranty`, `shoppingitem`, `keydate`, `catchup`, `child`, `milestone`, `trip`, `tripitem` (booking, packing, itinerary), `recitem`, `releasewatch` (cached TMDB/RAWG matches and "not for me"), `skill`, `skilllevel`, `practicelog`, `learnitem`, `trophy`, `unlock` (furniture, decorations and avatar parts), `treat`.
- `contact` gains `circle` (family, friend, partner) and `catchup_days`.
- Every new record carries the shared fields; `owner` and `sharing` are set so his wife can be linked later. Backed up before every merge; documented in `docs/data-model.md`. Nothing is renamed or dropped.

## Questions for Marcus
1. **Order:** Quarters first (A–F), then Rec Room, then Library, then rewards. Or would you rather have the Rec Room early, as a quick win?
2. **Family names:** should I set up the people now (your wife, Flynn, your brother, your parents) with you typing their names in the app, or bring them in from Contacts? Nothing is sent anywhere; it stays on the ship.
3. **New releases (Rec Room):** a free film-and-TV database (TMDB) can tell us when a new season comes out, but you'd need to make a free key. Or skip it and you type the date when you hear about one?
4. **Goal rewards:** what should finishing a goal give you? For example badges on a trophy shelf on the Bridge; a real treat you set yourself ("finish the EP → new headphones"), with the Vault checking you can afford it; unlocking room decorations; or a mix.
5. **Merging:** same as Phase 4: merge each slice and go straight to the next, with J waiting for the paid account?

## Marcus's answers (2026-12-07)
1. Order: Quarters (A–F), then the Rec Room, the Library, then rewards.
2. He types the people in himself in the app.
3. Yes to a release tracker for films, TV and games he'd be interested in, plus recommendations of existing things (G, item 21).
4. A mix: badges and trophies in a dedicated area, furniture and decorations for the rooms, and parts for the crew avatars. Real treats he buys himself are optional (I).
5. Merge each slice and carry on automatically; J waits for the paid account.
