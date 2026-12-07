# Waiting for the paid developer account

Everything we've skipped because it needs the paid Apple Developer account or testing on Marcus's real iPhone. It all gets done together at the end, once the account is active (decision D15).

**Rule for every session:** if a piece of work needs the paid account (signing, push, App Groups, Live Activities, share extensions, TestFlight) or can only be proven on the real iPhone, don't build or tick it in the simulator. Add it here under its phase, and carry on with the rest. Tick items here as they're done.

## 1. Getting onto the phone (do first)
- [ ] Marcus: Apple ID name change goes through, then he enrols in the paid program and tells Claude.
- [ ] Switch the Starship target to the paid team (change the bundle id if Apple won't move `com.flammington.starship` across).
- [ ] Build Release (it points at the Tailscale address) and install on the iPhone 17 Pro Max. Developer Mode is already on.
- [ ] Marcus pairs with the app password and sees the iPhone in the paired devices list.

## 2. Phase 0 (section D)
- [ ] Marcus ticks the acceptance checklist in `docs/phase-0.md` on the phone (Face ID, carousel, offline, ticking in flight mode, widget and web app still work, counts match).

## 3. Phase 1, slice H (`docs/phase-1.md`)
- [ ] 27. Install on the iPhone, then Phase 0's checklist (covered by sections 1–2 above).
- [ ] 28. Push notifications through Apple (APNs), with Done / Snooze / Skip buttons, through the suggestion budget, quiet hours and Focus modes.
- [ ] 29. Apple Reminders sync for the inbox, checked on the real phone.
- [ ] Marcus ticks the Phase 1 acceptance checklist on the phone.

## 4. Phase 2, slice H (`docs/phase-2.md`)
- [ ] 31. Share sheet: send any link from Safari or another app straight to the Opportunities Officer.
- [ ] 32. Lock-screen timer (a Live Activity) for paid hours.
- [ ] 33. Push notifications for follow-ups, invoice chases and the weekly digest, using the Phase 1 push work.
- [ ] Marcus ticks the Phase 2 acceptance checklist on the phone.

## 5. Phase 3, slice G (`docs/phase-3.md`)
- [ ] 23. WeatherKit in place of Open-Meteo, if Marcus wants it.
- [ ] 24. Taking clothes photos with the real camera, and how the cut-outs look on the phone.
- [ ] 25. Morning outfit notification with "Wearing this" and "Change" buttons, using the Phase 1 push work.
- [ ] Marcus ticks the Phase 3 acceptance checklist on the phone.

## 6. Phase 4, slice I (`docs/phase-4.md`)
- [ ] 24. Apple Health with real data on the phone: switch on the HealthKit capability for the device build (today it's simulator-only, see D23), then connect in Settings. Later, writing workouts and meals to Health.
- [ ] 25. The Watch app on the wrist: embed `StarshipWatch` in the phone app (an "Embed Watch Content" phase), sign both with the paid team, then a HealthKit workout session for heart rate and kilojoules burnt during a workout. Check the phone and Watch sync on the real devices (D28).
- [ ] 26. Barcode scanning and photo logging with the real camera.
- [ ] 27. Notifications with buttons: the evening check, wind-down, "workout in 30 minutes".
- [ ] Marcus ticks the Phase 4 acceptance checklist on the phone.

## 7. Phase 5, slice J (`docs/phase-5.md`)
- [ ] 29. Notifications with buttons for bin night, renewals, birthdays and catch-ups.
- [ ] 30. Reminders sync for chores and life admin, and the share sheet into the Rec Room ("add this show").
- [ ] 31. Taking document and warranty photos with the real camera.
- [ ] Marcus ticks the Phase 5 acceptance checklist on the phone.

## 8. Checks only the real iPhone can prove
Built and checked in the simulator already; still worth a look on the phone.
- [ ] Face ID on open and after 5 minutes away.
- [ ] Offline over a real connection: open in flight mode, tick a mission, capture on the train, then it syncs through Tailscale.
- [ ] The paid-work timer keeps time when the app is closed or the phone is locked, and Stop works after a few hours.
- [ ] The carousel feels smooth at 120 Hz, and haptics feel right.
- [ ] Bring people in from real Apple Contacts.
- [ ] Accepted ghost blocks show in Apple Calendar on the phone.
- [ ] The freedom celebration shows once per milestone, on the phone.
- [ ] The Scriptable widget and the web app still work alongside the app.
- [ ] The Bridge's morning outfit card (5–11am) and an event look in the top three, on the phone. Only checked by tests so far.
- [ ] Swiping layers in Try it on feels right on the phone.
- [ ] The trophy room, placed decorations and trophy crew looks look right on the phone.
