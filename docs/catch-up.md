# Catch-up — design features not built yet (no paid account needed)

**Status: asked for by Marcus on 2026-12-08** ("continue building out the missing features that don't require the paid developer account"). Each slice is its own branch and pull request; Marcus decides when they merge. Anything that turns out to need the paid account or the real phone goes on `docs/needs-paid-account.md`.

**Why:** a scan of `docs/design.md` against the code found these promised features missing. Backups off the Mac and on the phone are already done (D39).

**Rules as always:** additive schema only; plain rules run the day (no AI in any of these); every screen opens from cache; design tokens only; no third-party packages; the web app and widget keep working.

## Slices, in build order

### A. "Why am I seeing this?" and "Not relevant" (design §6) — built (D40)
1. Every top-three suggestion on the Bridge carries a one-line reason, built by rules from what scored it: the day type, the track, a due date, goal priority, how he's answered that kind before. Hidden until he taps the small info button (or long-presses).
2. **Not relevant** joins Done / Later / Skip. Three "not relevant" on the same kind of suggestion on the same kind of day stops that kind on that kind of day. He can see what's been quietened and bring it back (Settings).

### B. Evening wrap and Sunday planning (design §6) — built (D41)
1. **Evening wrap** on the Bridge after 7 pm: what got done today (missions, habits, workouts, wins), tomorrow at a glance (day type, first event, the top mission), and a wind-down line. A card, never a notification.
2. **Sunday planning** (about ten minutes, led by Navigator): look back (wins, what slipped, energy), pick the week's focus (one or two goals), go through the week's ghost blocks (accept, move, skip), what's coming up (events, deadlines, birthdays, bills, invoices, the Scout's picks), and lock it in. The focus goals score higher on the Bridge all week. Offered on Sundays from the Bridge; can be opened any day.

### C. App-wide Settings (design §2, §8) — built (D42)
1. **AI spending:** calls today and this month, US$ spent against the cap, a warning from 80%, when it resets. Read only — the caps are never changed from the phone.
2. **Ship status:** online or not, and when it last answered.
3. **Notifications:** daily budget and quiet hours, editable.
4. **Export everything:** a JSON export of every table (no secrets, no tokens), shared from the phone.

### D. Bank statements into the Vault (design §8) — built (D43)
1. Import a CSV statement from Files. The common Australian bank layouts are recognised; anything else asks which column is the date, the amount and the description. Nothing is saved until he says so; a re-import never doubles up.
2. Spending by category for the month, with plain categorising rules he can correct (correcting one teaches the rule). Money is integer cents. No bank logins, ever.

### E. Accessibility (design §10) — built (D44)
1. Reduce Motion: the carousel snaps without spinning, celebrations become a simple fade.
2. Larger text: key screens checked at the biggest sizes; nothing clipped that matters.

## Later (not in this round)
- Monthly check and seasonal planning (they build on B).
- Undo history for crew edits.
- Trello sync (needs Marcus's own Trello key) and the Watch screens check in the simulator.
- Parking lot: boss fights, packing lists for events, seasonal wardrobe clear-outs.
