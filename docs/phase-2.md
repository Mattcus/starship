# Phase 2 — Shuttle, Comms and Vault: "the ship works on my freedom"

**Goal:** the iPhone app runs the side of life that leads out of the day job. The Shuttle finds paid work and keeps the pipeline moving. Comms plans what to post and where to be seen. The Vault shows where the money comes from, logs paid hours and commissions with a tap, and tracks the freedom milestones.

**Built while we wait for the paid developer account.** As in Phase 1, everything is built and checked in the simulator against the preview server. The few pieces that need the paid account or the real phone come last (section H). Each slice is its own branch and pull request, merged only when Marcus approves.

**Already on the server (reuse, don't rebuild):**
- the opportunity pipeline: opportunities, sources and source checks, fit scores, the deck, briefs, decide / activate / not this time / outcome / reopen / merge (`/api/opportunities…`);
- pitch and cover-letter drafts (`/api/opportunities/{id}/draft`), the bio and portfolio profile (`/api/profile`) and past credits;
- the contact book (`/api/contacts`);
- invoices, received income, past income and the money tally (`/api/invoices`, `/api/money/…`);
- the financial profile (replacement target, monthly expenses, leave-by date);
- Clara as Comms Officer, the crew chat with approvals, the suggestion budget and the Claude spending caps.

**Live data today (read-only check, 2026-12-06):** 29 opportunities (most closed), 20 sources, no contacts, no invoices and no received income yet. So the Shuttle has real data to show, and the Vault starts nearly empty.

**Out of scope:**
- budgets, everyday expenses, bills and savings goals (a later Vault pass);
- channel stats for Comms;
- reading email for the Scout or for invoices;
- the Apple Watch;
- Wardrobe and the rooms after it, and final diorama art.

## Slices, in build order

### A. Shuttle: the pipeline on the phone
1. **Pipeline board.** Opportunities grouped by stage, using the design's names over the server's existing stages: Found (`new`), Shortlisted (`interested`), Drafting, Sent (`applied`), Follow-up, and Won / Lost / Parked (`closed` with its reason, or `archived` with a revisit date). No stage is renamed on the server.
2. **Opportunity detail.** What it is, who it's from, the deadline, fit score with its one-line reason, the next action and the linked contact and project.
3. **Move it along.** Shortlist, mark sent, mark won or lost (with the amount if won), park until a date, or "not this time". These work offline and sync later.
4. **Add one.** Paste a link or type it in. The existing extractor fills in the details when Claude is within its caps; otherwise Marcus fills them in himself.
5. **Follow-up rule (no AI).** Seven days after Sent with no change, a follow-up suggestion goes through the suggestion budget.
6. **`GET /api/v2/shuttle`** returns the board in one request, shaped for the screen.

### B. The contact book (shared by the Shuttle and Comms)
7. **Contacts list and detail.** Organisation, field, role, notes, links, last contacted, and their opportunities.
8. **Add and edit** on the phone, offline. "Contacted today" in one tap.
9. **Import from Apple Contacts.** Marcus picks who to bring in. App-only details stay in Starship and are never written back to Contacts.

### C. Drafts and the bio library
10. **Pitch and cover-letter drafts** for an opportunity, made from the bio, portfolio links and past credits. They use Claude within the existing caps, and are never sent by the app: Marcus edits, copies or shares them himself.
11. **Bio library on the phone.** Edit the bio, skills, tone and portfolio links, and add, edit or hide past credits from pitches.

### D. The Scout
12. **A new crew member in the Shuttle seat**, with a name and look Marcus chooses (the Phase 1 avatar builder). The Scout starts fresh: the old Telegram system is not part of Starship any more (decision D12), so nothing moves over from it. The Scout runs the existing source checks; it does not get new sources or scanners in this phase.
13. **Ranking.** Anchor-income opportunities first, then creative fit, then effort, using the existing scoring weights.
14. **Weekly digest.** The best new opportunities are gathered into the Sunday planning session rather than drip-fed through the week. Only a deadline closer than the next Sunday comes through earlier, inside the suggestion budget.
15. **Chat with the Scout** like the rest of the crew. Its proposals (shortlist this, park that) need Marcus's approval.

### E. Comms
16. **Channels, set up in the app.** Marcus adds, renames, reorders, pauses or removes channels from the Comms room itself, with no app update. Each channel has a name, a kind (social, video, blog, newsletter, other), whether it's personal or the business, an optional link, and how often he'd like to post. Starting set, while the wider digital rebuild is still being decided:
    - Instagram: the main social platform;
    - YouTube: long-form videos;
    - Marcus Galic blog (personal);
    - Flammington Studios blog (the business).
    A removed channel is hidden rather than deleted, so its past posts keep their history.
17. **Content calendar.** Posts by date across the channels, split into personal versus Flammington Studios. Each post moves from idea → drafting → ready → posted. Posting is done by Marcus outside the app; he ticks it as posted. One idea can be planned for several channels (for example a YouTube video with an Instagram teaser and a blog write-up).
18. **Ideas inbox.** Anything can be flagged "post-worthy": a finished Studio mission or project, an inbox item, or something Marcus types. Clara can suggest ideas too, for Marcus to accept.
19. **Caption drafts** in Marcus's voice from Clara, within the Claude caps. Never posted by the app.
20. **Batch content days.** On a free creative day with ideas waiting, a rules-based ghost block offers a content session instead of daily posting pressure.
21. **Visibility excursions.** Networking, press, interviews, podcasts and showcases from the shared pipeline show in Comms, each with a reason to go, someone to talk to and a topic.

### F. Vault: income streams and invoices
22. **Income streams.** The Day Job (BRX salary), Aspect Visuals hours, freelance, Flammington, and game and creative earnings. Each has a kind (salary, hourly, commission, other), a track and an expected monthly amount. The streams start with no amounts; Marcus fills in the amounts and the Aspect Visuals rate himself on the phone, and screens show "not set yet" until he does. Any stream can be edited, paused or removed, the Day Job included.
23. **Income received** is logged against a stream (and a project, when there is one). It feeds the existing money tally.
24. **Invoices** shown as sent, due, paid and overdue. An overdue invoice brings a chase suggestion through the budget. Marking one paid records the income.
25. **Tax set-aside.** A percentage Marcus sets. Each payment shows how much to put aside, and the Vault shows the running total.

### G. Paid hours, commissions and freedom milestones
26. **Mark work as paid.** Any project or mission can be hourly (with a rate) or a commission or fixed fee, linked to an income stream.
27. **One-tap timer.** Start it from a paid mission or from "Doing it". Hours can also be added afterwards in two taps. It works offline.
28. **Commissions.** The fee, the deposit and payment milestones with due dates. Each milestone is an invoice.
29. **Invoice drafts from hours (rule, no AI).** Unbilled hours and due milestones turn into invoice drafts for Marcus to check and send himself.
30. **Freedom milestones.** Income outside the day job, averaged over the last three months, against the replacement target from the financial profile. Milestones at 25%, 50%, 75% and 100%, a runway meter (savings Marcus enters ÷ monthly expenses), and a small celebration the first time each milestone is hit. They show in the Vault and as a goal on the Bridge.

### H. Needs the paid developer account or the real phone (last)
31. **Share sheet:** send any link from Safari or another app straight to the Opportunities Officer (once the Scout; see D15).
32. **Lock-screen timer** (a Live Activity) for paid hours.
33. **Push notifications** for follow-ups, invoice chases and the weekly digest, riding on Phase 1's push work.

## Data changes (all additive)
- New tables: `incomestream`, `worklog` (timer and added hours), `contentchannel` (the channels Marcus sets up), `contentpost` (content calendar and ideas).
- New nullable columns: `receivedincome.stream_id`; on `project` and `projecttask`, how they are paid (`paid_kind`, rate or fee in cents, `stream_id`); the tax set-aside percentage and savings amount on `financialprofile`.
- The Scout is a new `crewmember` row in the Shuttle seat.
- The live database is backed up before each merge, and `docs/data-model.md` documents every change. Nothing is renamed or dropped.

## Acceptance checklist (Marcus ticks these on his phone)

- [ ] The Shuttle shows my pipeline by stage, and I can shortlist, mark sent, win, lose or park an opportunity, even offline.
- [ ] I'm reminded to follow up a week after sending, inside my daily budget.
- [ ] I can add a contact, or bring one in from Apple Contacts, and see their opportunities.
- [ ] I can get a pitch or cover-letter draft, edit it and copy it. Nothing is ever sent for me.
- [ ] The Scout has a seat, a look and a weekly digest on Sundays.
- [ ] I can add, change or remove my Comms channels from the app.
- [ ] Comms shows my content calendar, personal and business, and I can flag ideas from any room.
- [ ] The Vault shows my income streams, including the Day Job, which I can edit or remove.
- [ ] I can start a timer on paid work, or add hours afterwards, and turn them into an invoice draft.
- [ ] I can track a commission's deposit and milestones.
- [ ] Freedom milestones show how far my outside income is towards replacing the day job.
- [ ] The web app and widget still work.

## Definition of done
- Every slice is merged after Marcus approves its pull request.
- All tests pass, apart from the known date-dependent ones.
- The live server is backed up before, and restarted after, each merge.
- `docs/status.md` and `docs/data-model.md` are updated.
