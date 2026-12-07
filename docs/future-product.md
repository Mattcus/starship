# Future standalone product: features and changes

Ideas for turning Starship into an app other people can use, not just Marcus. **Nothing here is decided or scheduled.** The personal app comes first, and none of this gets built until Marcus says so. Add to this page whenever the idea comes up; newest discussion notes at the bottom.

## The pitch

One app for your whole life, as small or as big as you want it. Pick the rooms you need, switch off the rest, and a crew helps you run it. You're the captain.

- **All-in-one on purpose.** Each room may not go as deep as a specialist app, but the rooms know about each other, and no standalone app can do that. Gym day changes tonight's dinner. A heavy week turns down creative prompts. The Bridge's top three draws from everything.
- **Light or full, your choice.** Someone who only wants a calendar and a budget gets a two-room ship. Someone like Marcus gets the whole thing. Same app, no clutter.

## Principles for a product version

1. **Simple on the surface, deep underneath.** Every screen works well with the recommended defaults. Deeper settings are there for people who want them, one step away, never in the way.
2. **Recommended defaults everywhere.** Every choice comes with a sensible pick already made. "Skip" is always fine. Nobody should have to decide anything before the app is useful.
3. **Don't overwhelm.** Ask only what's needed now. A room asks for its own details the first time you open it, not during setup.
4. **Off really means off.** A room switched off is gone from everywhere, but its data is kept (see below).
5. **The existing principles still hold.** Daily use never waits on AI. Quiet by default. The crew proposes; you approve. Fun, not childish.

## Room settings

| Setting | What it means |
|---|---|
| On | In the carousel. Its crew member is aboard. It feeds the Bridge, crew chats, notifications and search. |
| Dimmed | Still visible but quiet: no suggestions, no notifications. |
| Off | Gone everywhere: not in the carousel, the Bridge, crew chats, the crew's thinking, notifications or search. Its data is kept, so switching it back on brings everything back. |

- **Each room has a simple-to-detailed setting** as well as on and off. Examples:
  - Kitchen: "just tonight's dinner" or full kilojoules and macros.
  - Vault: "spending only" or income streams, invoices and freedom tracking.
  - Gym: "log a workout" or full plans, places and equipment.
- **Links between rooms fade out gracefully.** If the Gym is off, dinner suggestions simply stop mentioning workouts. Nothing breaks and nothing asks about it.
- **Every room follows the same rule** for what it adds to the Bridge, crew chats, notifications and search. "Off" then simply means "adds nothing", and it can be tested room by room. Without this, every on/off combination is a different app to test.

## Onboarding

Everyone sets up their ship the first time they open the app. Every step has recommended defaults and can be skipped.

1. **Welcome.** What Starship is in one screen, and "you're the captain".
2. **Pick a starting kit**, or build your own:
   - **Side project:** Bridge, Studio, Vault.
   - **Family:** Bridge, Quarters, Kitchen.
   - **Health:** Bridge, Gym, Kitchen, Observatory.
   - **Everything:** all rooms on.
   - **Just the basics:** Bridge and Navigation.
3. **Choose your rooms.** The kit's rooms are already on; switch rooms on or off and drag to reorder. A short line says what each room does. Rooms can be added later. That's part of the game: your shuttle grows into a starship.
4. **Create your crew.** Each room you picked comes with a ready-made crew member (name, look, personality). Keep them, or customise names, looks and how they talk. Deep customisation is optional.
5. **Your details:**
   - Your name, and what the crew calls you.
   - Where you are: time zone and weather.
   - Your work pattern: office, home and days off. This drives the day job and creative tracks.
   - Who's in your household, if the Quarters is on.
   - Notification limit and quiet hours. The defaults are quiet.

   Each detail is optional. Rooms ask for their own details later (e.g. the Vault asks about income when you first open it).
6. **Or set up by chatting.** Instead of the forms, tell a crew member about your life and they fill it in for you to approve. This uses AI once, at setup, which fits the "AI does setup, plain rules run the day" principle.
7. **First Bridge.** You land on a Bridge that already has something useful on it, even with no data yet.

## Levels of customisation

- **Surface:** the defaults. Works out of the box.
- **Tweak:** settings inside each room (simple or detailed, what shows, when it nudges).
- **Deep:**
  - Rules: categories, routines and what counts as a busy day.
  - Crew personalities and looks.
  - Room names and order, custom fields, and data export.

## What would have to change

- **Where it runs.** Today it runs on Marcus's Mac mini through Tailscale. A product needs either:
  - a hosted server: accounts, security, backups, hosting costs, and holding strangers' data; or
  - everything on the phone, synced through iCloud: more private, but a big rework.

  This is the biggest job.
- **Things built around Marcus that need generalising:**
  - Melbourne time.
  - Australian bank layouts.
  - Day Job and Creative tracks.
  - His family setup.
  - The room list and crew.
- **AI costs.** Crew chat costs money per user, so it needs a subscription, or a free tier without chat. Pricing idea: rooms free, the AI crew is the paid part.
- **Sensitive data.** Bank statements, health and children's details. That brings Australia's Privacy Act, App Store review rules for health and kids' data, and a privacy policy. CSV import with no bank logins already helps.
- **The name.** "Starship" is crowded (SpaceX and several software products). Check trademarks before committing.
- **Support and time.** Someone has to answer questions and fix things for other people.

## Cheap ways to test before building

- Describe it to 5–10 people who'd fit and watch for "when can I have it?", not "that's cool".
- A one-page site with screenshots and a waitlist.
- Once the paid developer account is active: TestFlight with a small invite-only group for a month. Check whether they still open it in week 4.

## Work in the personal app that also helps a product

- **Off really means off.** Today, off rooms are hidden from the carousel and their crew member isn't seated, and the Wardrobe checks its room is on. Other rooms may still feed the Bridge, crew chats or notifications while switched off. Not started.
- **One rule per room** for what it adds to the Bridge, chats, notifications and search. Not started.

## Open questions

- Hosted server, or everything on the phone with iCloud?
- Which starting kits, and what's in each?
- How much of the crew is free?
- Shared ships (a partner or family) at launch, or later?
- A new name?

## Discussion notes

- **2026-12-08.** Marcus thinks there's a market for an all-in-one app even if standalone apps do each part better. The key is heavy customisation, so the app can be as light or as full as each person wants. Switching a room off should hide it from the carousel and leave it out of crew chats and the crew's thinking. A product would need onboarding where people set up their rooms, create their crew and fill in their details. Everything should offer deep customisation for those who want it, with surface-level simplicity and plenty of recommended defaults so nobody is overwhelmed.
  - Other directions considered: a narrower "day job plus side project" planner, cosy family life admin, or keeping it personal and sharing how it's built. Marcus prefers the customisable all-in-one.
