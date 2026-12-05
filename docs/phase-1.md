# Phase 1 — Bridge, Navigation and Studio: "the ship runs my day"

**Goal:** the iPhone app becomes the place Marcus runs his day from. It knows what kind of day it is and what fits right now. He can talk to the crew, plan with the calendar, and move his creative projects forward, all without opening the web app.

**Built while we wait for the paid developer account.** Everything here is built and checked in the simulator against the preview server. A few pieces need the paid account and come at the end (section H). Each slice below is its own branch and pull request, merged only when Marcus approves.

**Already on the server (reuse, don't rebuild):**
- crew chat and group chat with approvals (`/api/chat`, `/api/team-chat`);
- daily briefings and nudges;
- the "now" logic (`now.py`);
- proposed calendar blocks (ghost blocks), plus calendar events and sync status;
- search (`/api/search`);
- quests, missions and steps;
- the Claude spending caps (`ai.py`);
- nightly backups.

**Out of scope:**
- Shuttle, Comms and Vault features (Phase 2);
- Wardrobe and the rooms after it;
- final diorama art;
- the Mac app and widgets.

## Slices, in build order

### A. Context engine: day types and time of day (server, rules only)
1. **Day type from the calendar.** One of office day, work-from-home day, day off, family day, show/rehearsal day, or sick/low-energy day. It's worked out each morning from day-job events and their tags (`CalendarRole` / `EventRule`).
2. **One-tap overrides.** "Not working today", "Low energy", "Sick", "Family day" and "Deep-work day". They're stored per date and win over the calendar.
3. **Time-of-day segments.** Morning, commute, work hours, lunch, after work, wind-down and sleep. The times come from schedule settings and the day type.
4. **Tracks switch on and off with them.** Day Job is silent outside day-job hours. Creative is boosted on days off. Family time beats anything flexible. Quiet hours stay quiet.
5. **`GET /api/v2/context`** returns today's day type, the current segment, the tracks that are active, and the overrides on offer. The Bridge and carousel responses carry it too.
6. **Tests:** a table of example days and times, each with the expected day type, segment and tracks.

### B. The Bridge, in full
7. **Now card.** It shows the day type and the current segment, plus the single best thing to do now. Tapping the day type opens the override chips.
8. **Top three suggestions.** They're scored by rules: fit with the day type and track, goal priority, urgency, and how Marcus has responded to similar suggestions before.
9. **Next event and up next.** The next calendar event, plus the next few missions from every room's active goals.
10. **Goals and quests panel.** Every active goal, with progress bars. Tapping one opens it in its room.
11. **Morning brief.** Today's briefing as a card in the morning, folded away after midday.
12. **Inbox and quick capture.** A text field at the top. Anything typed lands in the inbox (or in a room, if the rules can tell where). Inbox items can be sorted into a room or ticked off. This works offline.

### C. Talk to the crew
13. **Crew list.** Tapping a crew bubble anywhere opens that member's chat.
14. **One-to-one chat.** Messages and replies, with approval buttons when a member proposes a change. Sending works offline and waits in the queue. Replies need the server and Claude, within the existing caps.
15. **Group chat.** One thread for info dumps. The app shows the short "filed where" summary.
16. **Crew notes.** Notes appear as speech bubbles in the room they belong to.

### D. Navigation
17. **Day, week and month views** of the calendar. Day types and segments are shaded on the day view.
18. **Ghost blocks.** Proposed blocks appear faded, and Marcus can accept, move or skip each one. Accepted blocks go to Apple Calendar through the existing sync.
19. **Event detail.** Shows which room and track the event belongs to, with prep notes.

### E. Studio
20. **Project detail.** Progress, deadline, next actions, key info, and missions with their steps.
21. **Add and edit.** Add or edit missions and steps; reorder and complete them. All of this works offline.
22. **"Nothing scheduled: why not work on X?"** A rules-based card on creative days when no studio block is booked.

### F. Search, habits and routines
23. **Search** across projects, missions, events, contacts, opportunities and chat, from the top of the Bridge.
24. **Habits and routines.** Habits are simple repeating ticks with a streak. Routines are a timed list of steps, like a morning or wind-down routine. Both show on the Bridge when they fit the current segment.

### G. Crew look
25. **Avatar builder.** A layered vector bust: skin, face, hair, eyes, brows, eyewear, facial hair, headwear, collar and background. It has a randomise button and four expressions. The look is saved on the crew member and drawn on the phone; no AI is needed.
26. **Crew in their rooms.** Each crew member stands at their spot in their room on the carousel.

### H. Needs the paid developer account (last)
27. **Install on Marcus's iPhone**, then Phase 0's acceptance checklist.
28. **Push notifications through Apple (APNs)**, with action buttons (Done, Snooze, Skip). They go through the existing suggestion budget, quiet hours and Focus modes.
29. **Apple Reminders sync** for the inbox, checked on the real phone.

## Acceptance checklist (Marcus ticks these on his phone)

- [ ] The Bridge says what kind of day it is, and I can change it with one tap. Every room re-plans.
- [ ] The Now card fits the time of day. There are no day-job prompts outside work hours, and nothing during quiet hours.
- [ ] I see a top three, the next event, my goals with progress, and this morning's brief.
- [ ] I can type something into quick capture on the train, and it lands in the inbox or the right room.
- [ ] I can chat with Eleanor, Clara and Maya, and approve or decline what they propose.
- [ ] Navigation shows my day, week and month. I can accept, move or skip ghost blocks, and accepted ones appear in Apple Calendar.
- [ ] In the Studio I can add, edit, reorder and tick missions and steps, even offline.
- [ ] Search finds projects, missions, events, contacts and chats.
- [ ] I can tick habits and follow a routine.
- [ ] I can build each crew member's look, and they appear in their rooms.
- [ ] Notifications arrive with action buttons, and never more than my daily budget.
- [ ] The web app and widget still work.

## Definition of done
- Every slice is merged after Marcus approves its pull request.
- All tests pass, apart from the known date-dependent ones.
- The live server is restarted after each merge.
- `docs/status.md` is updated.
