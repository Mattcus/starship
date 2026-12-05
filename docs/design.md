# Flammington Life App — Master Design Doc

Dec 4, 2026 · @Marcus Galic

## 1. Vision and principles

One native app that holds my whole life in one place (creative work, the day job, health, style, money, family, social and downtime) and filters the noise down to a few smart suggestions. It should feel like a simple, bright video game: rooms to visit, a crew to talk to, a character to build. It should not feel like admin.

**Principles**

- **Filter the noise.** The Today screen shows three suggestions at most. Everything else waits quietly in its room until it matters.
- **AI sets things up, code runs them.** AI handles setup, tagging, planning and writing the rules. Daily use runs on fast, predictable code with no AI.
- **Everything talks to everything.** All rooms share one data core, so training can see the calendar, the stylist can see the weather and the event, and finance can see freelance invoices.
- **Every piece of data can be read and edited** by me and by the crew. No black boxes.
- **Adapts without nagging.** It reads context (calendar, health, my taps) and goes quiet when something isn't relevant.
- **Fun and simple.** Big elements, bright colours, game-like progress. Sleek and modern, not childish.
- **Built for me first.** It could become a product later, but there are no compromises for other users now.
- **Don't break what works.** The current Starship keeps running until the new app has proven stable.

## 2. Architecture

**Main pieces**

- **iPhone app (SwiftUI)** is the main interface. It reads Apple Health, Calendar and Reminders, runs Apple's on-device model for small AI tasks, and keeps a local database so it works offline.
- **Mac app (later)** is built from the same SwiftUI codebase, so most of the code is shared.
- **Home server (Mac mini today, gaming PC for heavier models)** runs the crew scheduler, meetings, background jobs, the opportunity scanners, sync, and a larger local model through Ollama. It's reachable from anywhere through a private network such as Tailscale, so nothing needs to be exposed publicly.
- **Cloud AI (Claude API)** is only for heavy jobs.

**AI tiers (route every request to the cheapest tier that can handle it)**

| Tier | Runs on | Used for |
| --- | --- | --- |
| 0: No AI | Rules engines | Outfit picks, workout scheduling, day modes, reminders, notification filtering |
| 1: On-device | iPhone (Apple Foundation Models) | Sorting quick captures into rooms, tagging, short crew replies, summaries |
| 2: Local server | Mac mini / gaming PC (Ollama) | Crew meetings, daily planning, group chat triage, longer chats |
| 3: Cloud | Claude API | Pitch emails, cover letters, weekly review, wardrobe photo tagging, meal photo logging, skill level checklists, building new rules |

**Shared data core**

One schema that every room and crew member reads and writes. Core entities:

- Project, Task, Work block, Event, Time request (ghost block)
- Person / Contact, Child profile, Opportunity, Content post
- Goal, Milestone, Quest, Habit, Skill, Learning item
- Wardrobe item, Outfit, Workout, Exercise set, Body stat
- Meal log, Food item, Recipe, Grocery item
- Transaction, Income stream, Invoice, Bill, Savings goal, Freedom milestone
- Media item (with a Now Playing flag), Home task, Life admin item, Document
- Check-in, Log entry, Win
- Dump (raw capture), Suggestion, Feedback signal, Crew member, Rule

Every entity carries **room**, **track** (Day Job / Creative / Life), **tags** and **source** (manual, Apple, AI, import), so any rules engine or crew member can filter it.

**Rules engines.** Each room has a rules engine written in plain code (for example, the outfit engine or the training planner). The AI's job is to create and adjust the inputs those engines use (tags, weights, rules), not to make every daily decision itself.

**Running alongside the current Starship**

1. The new app starts as a separate system that reads the existing Starship project data **read-only**.
2. The Telegram crew keeps running unchanged.
3. Crew members move over to the new app one at a time.
4. Cutover happens once the new app has run stable for 3–4 weeks with no missed notifications or data loss. Then the Telegram bot retires, or stays on as an extra channel.

**Reliability, cost and security**

- **Offline first:** the phone keeps its own copy of the data and works fully without the server. Rules engines and the on-device model run locally. Changes sync once the server is back.
- **Failure handling:** if the Mac mini is down, the crew pauses quietly and catches up when it returns. Missed scheduled jobs re-run once, instead of sending a flood of late notifications. A small status light in Settings shows whether the server is online.
- **Backups:** automatic daily encrypted backups kept somewhere other than the Mac mini (for example iCloud plus an external drive), with a one-tap restore.
- **AI spending cap:** a monthly limit for cloud AI calls, a warning at 80%, and automatic fallback to local models once the cap is reached. A usage view breaks it down by crew member and by job.
- **Security:** data encrypted on the device and the server, Face ID to open the app (with an option for stronger locks on the Vault and Observatory), private network access only, and API keys kept in the Keychain.
- **Ready to share later:** every record has an owner and a sharing field from day one, so a second person (my wife) can be added later with her own space plus shared spaces, without a rebuild. For now it's designed for me only.

## 3. Context engine: day modes and tracks

The context engine decides what's relevant right now. It's mostly rules-based and runs every morning and whenever something changes.

**Two separate work tracks**

- **Day Job track** (BRX, Aspect Visuals hours) is only active on day-job days and hours, which it reads from the calendar. On any other day it goes silent. The day job is fully editable: change jobs or hours, or switch it off completely if I go fully freelance, and the Vault, Navigation and day types update to match.
- **Creative / Career track** (freelance, Flammington, JetLance, outreach, music, film) is always on. It **ramps up** on days off from the day job instead of switching off.
- **Life track** (health, style, family, social, money, downtime) is always on, weighted by the type of day.

**Day types** (worked out automatically from the calendar, changeable with one tap)

| Day type | Day Job | Creative | Life |
| --- | --- | --- | --- |
| Office day (commute) | Active in work hours | Light: commute-friendly tasks (listen, plan, sketch ideas) plus one small evening task | Quick workout or rest |
| Work-from-home day | Active in work hours | One lunchtime or after-work block | Workout in the commute time I've saved |
| Day off from the day job | Silent | **Boosted**: 2–3 focused blocks around family time | Normal |
| Family day | Silent | Off, or one optional idea only | Family and social first |
| Show / rehearsal day | As scheduled | Minimal | Rest and recovery |
| Sick / low-energy day | Silent | Off | Rest only |

**Time of day: what's happening now**

The day type sets the overall shape of the day. A live time-of-day layer decides what fits **right now**, using the clock, the calendar, my usual routine, and my actual wake and sleep times from Apple Health.

| Time segment | What fits |
| --- | --- |
| Morning (wake → leave or start work) | Morning brief, outfit pick, log breakfast, short workout window |
| Commute (office days) | Audio-friendly tasks, planning, voice dumps, podcasts |
| Work hours | Day-job track only. Creative ideas get saved for later, not pushed |
| Lunch / breaks | Quick log of the meal, a short creative or admin task, a walk |
| After work / early evening | Family first (dinner, kid's bedtime routine), then a creative block |
| Wind-down | No work prompts. Rec Room picks, evening wrap, sleep prep |
| Sleep / quiet hours | Silent |

- A live **Now** card on the Bridge shows the current segment and the single most relevant thing to do.
- **Suggestions expire with their window.** A missed morning workout doesn't nag at 10pm; it gets quietly moved to the next suitable slot.
- **During a calendar event**, everything except urgent items is held until the event ends.
- Segment times adjust from real data (when I actually wake up, leave and go to sleep) and from my taps, not fixed clock times.

**Signals it reads:** calendar events and their tags, Apple Health (sleep, activity), time of day, optional location (home / office / commuting), and my manual overrides.

**Quick overrides on Today:** chips like *Not working today*, *Low energy*, *Sick*, *Family day*, *Deep-work day*. One tap and every room re-plans.

**Hard rules**

- Family time always beats anything flexible.
- Quiet hours are never broken except for genuine deadlines.
- No day-job prompts outside day-job hours.

## 4. Rooms

Each room is its own page with its own colour and its home crew member's bubble in the corner. Crew members can also pop up in other rooms (see section 5).

| Room | What it holds | Home crew |
| --- | --- | --- |
| Bridge | Today / home | None: I'm the captain |
| Navigation | Calendar and events | Navigator |
| Studio | Creative projects | Project Lead |
| Comms | Social media, marketing, press, networking | Comms Officer |
| Shuttle | Outreach for jobs, clients and opportunities | Scout |
| Vault | All money, including the day job as an income stream | Quartermaster |
| Gym | Workouts, build tracking, Apple Watch | Coach |
| Kitchen | Kilojoules, meals, groceries | Cook |
| Wardrobe | Clothes and outfits | Stylist |
| Quarters | Kids, partner, friends and family, home, trips, life admin | Steward |
| Rec Room | Watch / play / read list | Rec Officer |
| Observatory | Wellbeing, meditation, reflection | Wellbeing Officer (also roams) |
| Library | Learning and skills | Librarian |

### Bridge (Today / home)

- The **Now** card, today's day type, the top three suggestions and the next event.
- **Up next:** the next few tasks drawn from every room's active goals.
- **Goals and quests panel:** every active goal across all rooms in one place, with progress bars, to view and edit. Each goal still belongs to its room (see section 8).
- **Highlights from every room:** the most pressing or best-timed goal tasks, habits and routines for right now.
- **Inbox:** a catch-all for loose tasks that don't belong anywhere yet, synced with Apple Reminders. Sort them into rooms later, or just tick them off.
- Status bar: energy (from sleep) and this week's progress.
- Quick capture: type, talk or share anything and it gets sorted into the right room.
- A quick wellbeing check-in.
- Search across everything, from the top of the Bridge (see section 10).

### Navigation (calendar and events)

- Two-way sync with Apple Calendar, with day, week and month views.
- Day types and time-of-day segments shown on the timeline.
- Rooms ask for time (a gym session, a studio block, date night), and the requests appear as faded **ghost blocks** that I accept, move or skip.
- The Navigator sorts out clashes between rooms and protects family time and quiet hours.
- Day-job hours and the office vs WFH pattern live here, which is what keeps work prompts on and off at the right times.
- Travel and commute time, and **event prep cards** that pull from other rooms: an outfit from the Wardrobe, a gift from the Quarters, materials from the Studio.

### Studio (creative projects)

- A project log covering finite projects (a game, a film score) and ongoing ones (building up assets, professional development).
- Visual progress, deadlines, next actions and key info.
- Suggested work blocks, sent to Navigation as ghost blocks.
- "Nothing scheduled: why not work on X?" nudges on creative days.
- Milestones and finished work get handed to Comms as potential posts.

### Comms (social media, marketing and press)

- A content calendar across channels (Flammington, YouTube, personal), split into **work and brand marketing** and **personal**.
- An ideas inbox: any crew member can flag something as post-worthy from any room, such as a Studio milestone, a finished Gym goal or a behind-the-scenes moment.
- Caption and post drafts in my voice. Nothing is posted without my approval.
- Simple stats for each channel, tracked over time.
- **Visibility excursions:** networking events, journalism and interview opportunities, podcasts, festivals and showcases. These share the pipeline and contact book with the Shuttle.
- Introvert-friendly: batch content days rather than daily posting pressure, and events that come with a reason to go and a topic to talk about.

### Shuttle (outreach and opportunities)

- Excursions for work: job openings, freelance callouts, cold-outreach prospects, professional development, and tools to watch.
- Uses the pipeline, drafts and contact book described in section 7.
- **Shuttle vs Comms:** the Shuttle finds paid work and clients, while Comms builds an audience and gets me seen.

### Vault (finance)

- Budgets and expenses for general life, plus bills.
- **Income streams**, including the day job: BRX salary, Aspect Visuals hours, freelance, Flammington, game and creative earnings.
- Freelance invoices (sent, due, paid, overdue) with chase nudges, and a tax set-aside.
- **Paid work logging, made effortless:**
  - Mark any project or task as paid work: hourly (Aspect Visuals, freelance clients) or a commission or fixed fee.
  - **Hourly:** a one-tap timer starts from the task, the "Doing it" button, a lock-screen Live Activity or the Watch. I can also add hours afterwards in two taps.
  - **Commissions:** the fee, the deposit, payment milestones and due dates, all tracked.
  - Logged hours and commission milestones turn into invoice drafts automatically. Earnings feed the freedom milestones.
- Savings goals.
- **Freedom milestones:** income outside the day job tracked against a replacement target, a runway meter, and a small celebration each time a milestone is hit on the way to leaving the day job.

### Gym (training)

- Workout plans fitted to free slots, the type of day and recovery (sleep from Apple Health).
- **Start a workout** from the phone or the **Apple Watch**. The Watch app shows the current exercise and the sets, reps and weight, lets me tick each set off, and starts the rest timer automatically with a tap on the wrist when it's time to go again.
- Workouts are logged to Apple Health, including heart rate and kilojoules burnt, which feed the Kitchen's daily budget.
- A progressive overload rule suggests the next weight or rep target.
- Build tracker on a game-style scale (average → athletic → muscular), based on measurements, lifts and consistency.

### Kitchen (nutrition and meals)

- **Daily energy gauge** in kilojoules. The max is my base budget plus the kilojoules burnt through exercise, and what I eat fills it. Macro rings sit underneath.
- **Photo logging:** snap a meal, the AI estimates the food, portion, kilojoules and macros, and I confirm or adjust with a slider.
- **No-AI logging paths:** barcode scan, recent and favourite meals, saved recipes, quick add.
- Food data from an open food database, with Australian products and kilojoules as the default.
- Meal planning and a grocery list, shared with the Quarters.
- Writes meals to Apple Health. **Interim:** keep using Lifesum and read its data through Apple Health until this room is built.
- Light-touch nudges only, never guilt.

### Wardrobe (style)

- Closet catalogue from photos or descriptions, with the AI tagging each item once.
- The outfit engine (no AI) picks outfits from the weather, the event, the season, comfort and recent wears.
- Character-customiser view: swap pieces on an avatar like a game.
- Laundry and availability status, wear history, wishlist and gap finder.

### Quarters (home, family, social and life admin)

The Quarters is split into separate sections, so none of it is overwhelming:

- **Kids:** a profile for each child (another child can be added any time), milestones, routines (morning, bedtime), activity ideas based on weather and free time, enrolments for Flynn, kinder and school info, appointments.
- **My wife:** date-night ideas and a gentle nudge if it's been a while; gift and activity ideas ahead of birthdays, anniversaries and holidays; a wishlist memory of things she mentions; shared plans and goals; reminders to plan a break day for her.
- **Friends and family:** my brother, parents and friends, with a catch-up rhythm for each, a log of family dinners and get-togethers, birthdays, gift ideas, and event planning (guest list, who's bringing what).
- **Home:** maintenance schedule (mowing, bin night, filters, gutters), renovation and furniture projects and a wishlist, warranties and manuals, setting up the new house, and shared chores.
- **Trips and holidays:** each trip is a goal with:
  - A savings target, linked to the Vault.
  - A booking checklist: flights, accommodation, transport, activities, insurance.
  - A packing checklist, with outfit suggestions from the Stylist based on the trip's weather and activities.
  - An itinerary with dates and times that syncs to the calendar through the Navigator.
- **Life admin:** enrolments, medical and dental appointments, renewals (car registration, insurance), important documents, and a **pressing list**. Anything urgent there surfaces on the Bridge.

### Rec Room (entertainment)

- A watch / play / read list of shows, films, games, books and podcasts.
- **Now playing:** set the active show, game or book, with progress (episode, season, percentage).
- An Up Next queue, and picks based on time, mood and energy ("I've got 45 minutes").
- Reminders when a new season or release comes out for something on the list.
- A history of everything I've finished.

### Observatory (wellbeing, meditation and reflection)

A calm, quiet room to go to when I need it, and the home base of the Wellbeing Officer. It never pushes me to visit; it's there when I want it.

- **Calm mode:** one tap silences every crew member for a set time (1 hour, tonight, all day).
- **Breathe and reset:** short guided breathing exercises and simple meditations (2, 5 or 10 minutes). Pre-made, with no AI needed.
- **Check-ins:** a quick mood and energy tap that helps the context engine adjust the rest of the day.
- **Captain's log:** an optional reflection space. It takes a one-line entry, a voice note or a longer journal entry, with an occasional gentle prompt (never required).
- **Wins log:** finished quests, workouts, milestones and good moments, collected automatically from every room, to look back on when it feels like nothing is getting done.
- **Load view:** a simple picture of how much is on across all rooms this week, with the Wellbeing Officer's suggestions for what could be dropped, moved or delegated.
- **Rest planning:** plan a proper rest day or an evening off, protected in Navigation.
- **Wind-down:** an evening routine with a screen-off reminder and sleep prep.
- The Wellbeing Officer still roams: they can show up in any room's bubble and tell other crew members to ease off. Sleep and recovery data stay in the Gym, where they change the training plan.

### Library (learning and skills) — lower priority

- **Skills tree, Sims-style:** add any skill (Unreal Engine, orchestration, After Effects expressions, acting, public speaking) and watch it level up from 1 to 10.
- **How a level is earned.** A mix of things the app can actually measure:
  - Practice time logged, including Studio work blocks tagged with that skill.
  - Courses, tutorials and workshops finished.
  - Projects shipped that used the skill.
  - **Level checklists:** when a skill is added, the AI writes a short, concrete checklist for each level (for example, level 4 orchestration means "scored a 3-minute cue for strings and brass"). Ticking the checklist levels the skill up, and the app never guesses.
- **Learning list:** courses, books, tutorials and workshops I'm doing or want to do, with progress tracking.
- **Proactive finds:** the Shuttle's Scout also brings back new courses, workshops and training that match skills I'm building or gaps for upcoming opportunities.
- Practice suggestions fitted into free slots through Navigation.

## 5. Crew

**Default roster** (names, looks and personalities all editable)

| Role | Home room | Job |
| --- | --- | --- |
| Navigator | Navigation | Schedules time requests from every room, resolves clashes, manages day types |
| Project Lead | Studio | Keeps creative projects moving |
| Comms Officer | Comms | Content calendar, post ideas, press and networking |
| Scout | Shuttle | Finds work opportunities, drafts pitches, chases follow-ups |
| Quartermaster | Vault | Budget, invoices, income streams, freedom milestones |
| Coach | Gym | Workout plans, Watch sessions, build tracking |
| Cook | Kitchen | Energy budget, meal logging, meal plans |
| Stylist | Wardrobe | Outfits, wardrobe gaps, looks for events |
| Steward | Quarters | Kids, partner, family and friends, home, trips, life admin |
| Rec Officer | Rec Room | Now playing, up next, downtime picks |
| Wellbeing Officer | Observatory (roams everywhere) | Watches the overall load, check-ins, tells others to ease off |
| Librarian | Library | Skills tree, learning list, practice suggestions |

**No AI captain:** I'm the captain. The top three on the Bridge are chosen by the scoring rules in section 6.

**What I can customise for each member**

- Name, avatar (generated or uploaded, optionally animated), colour, title.
- Personality sliders: gentle ↔ blunt, playful ↔ serious, brief ↔ chatty, cautious ↔ ambitious.
- Instructions and priorities in free text (for example, the Stylist knows I like dark colours and comfort first).
- Room access: which rooms they can read and edit.
- Notification budget and active hours.
- AI tier: the cheapest tier they're allowed to use, and whether they may go to the cloud.
- Add, remove, clone or pause members. Themes reskin the whole crew (starship, fantasy guild, film crew and so on).

**Avatar builder**

- By default each crew member is a simple **vector bust** (head and shoulders) built in a game-style customiser.
- Options: skin tone, face shape, hairstyle and hair colour, eyes, eyebrows, eyewear, facial hair, headwear, outfit collar or uniform, accessories, background colour or room badge.
- Expressions (neutral, happy, thinking, concerned) for the bubble to show the mood of a message, plus subtle idle animation such as blinking and a small bob.
- Randomise button for quick setup, then fine-tune.
- Built from layered vector parts, so it stays sharp at any size, swaps colour with the theme, and can animate.
- An upload-an-image option for any member who should look different.

**How they behave**

- Each member has their own memory plus access to the shared data core.
- **Group chat:** for info dumps that every member sees. Each one decides whether it's relevant to them; most stay quiet. The app posts one short summary of what was filed where.
- **Meetings:** a short daily stand-up (summarised into the morning brief) and a weekly review. I get a digest, not a transcript, unless I open it.
- Members can read and edit projects, contacts and items within their permissions, and every change is logged so I can undo it.

**Crew roam between rooms.** Every crew member has a home room, but their bubble can pop up in any room when they have something genuinely relevant to say there. For example, the Comms Officer in the Kitchen could flag a post idea, the Coach in Navigation could point out a missed workout slot, and the Quartermaster in the Wardrobe could mention the budget before a purchase. Roaming only happens when the relevance score is high, and it counts towards the same daily notification budget.

## 6. Proactive system and notifications

**Suggestion pipeline**

1. **Triggers:** time of day, a calendar gap, an approaching deadline, a data change, a health signal, a new opportunity, weather, or a crew member's idea.
2. **Candidates:** each crew member proposes suggestions, using rules first and AI only when needed.
3. **Scoring:** fit with the day type and track, goal priority, energy, how urgent it is, and how I've responded to similar suggestions before.
4. **Budget filter:** a daily cap across all rooms (a starting point of 3 pushes a day), quiet hours, and iOS Focus modes.
5. **Delivery:** a push notification, a speech bubble from the crew icon, a Today card, or held back for the next digest.

**Quick action buttons on notifications**

- **Doing it** starts a timer or opens the task.
- **Later** offers 1 hour, tonight or tomorrow.
- **Not today**
- **Not relevant** teaches the rules engine.
- **Done**

**"Why am I seeing this?"** Every suggestion has a small, unobtrusive info icon (or a long-press) that reveals a single line, such as: *"Day off from the day job + free 2–4pm + JetLance demo due in 9 days."* It also offers *Show fewer like this*. The reason is hidden until I ask for it, so cards stay clean.

**Learning from taps (rules, no AI)**

- Three *Not relevant* taps on the same kind of suggestion in the same context means stop suggesting it in that context.
- *Not today* on a work block means move it to the next suitable slot.
- The crew can see these patterns and suggest rule changes in the weekly review.

**Regular rhythms**

- **Morning brief:** day type, top three, first event, and a quick accept or adjust of today's plan.
- **Evening wrap:** what got done, tomorrow's preview, a wind-down nudge.
- **Weekly review and planning:** one Sunday session (below) that looks back and plans ahead.
- **Monthly check:** big goals, build progress, money and wardrobe.
- **Seasonal planning:** every quarter, set or revisit the goals in each room.

**Weekly planning session (Sunday, about 10 minutes, led by the Navigator)**

1. A quick look back: wins, what slipped, energy for the week.
2. Pick the week's focus: one or two goals that matter most.
3. Go through the week's ghost blocks from every room and accept, move or skip them with a swipe.
4. Check what's coming up: events, deadlines, birthdays, bills.
5. Lock it in. The crew works from this plan all week.

The weekly review is folded into this session, so there's only one weekly ritual.

**Tone rules:** encouraging, never guilt-tripping. Streaks can be paused without penalty, and a missed day is never framed as failure.

## 7. Opportunities system

**Categories:** job openings (flexible, remote or part-time), freelance callouts, cold-outreach prospects, events and networking, professional development, social media and marketing opportunities, interviews, journal and press outreach, and new tools to watch.

**Who handles what:** the Shuttle (Scout) handles paid work, such as jobs, freelance, cold outreach, professional development and tools. Comms (Comms Officer) handles visibility, such as networking, press, interviews, podcasts and showcases. Both use the same pipeline and contact book, and courses found by the Scout go to the Library.

**Pipeline stages:** Found → Shortlisted → Drafting → Sent → Follow-up → Won / Lost / Parked.

**Features**

- **Sources:** saved searches on job boards and freelance sites, RSS feeds, email (with permission), and the iOS share sheet so I can send any link straight to the Scout.
- **Match score** for each opportunity against my goals, with anchor-income opportunities ranked first, then creative fit, then effort.
- **Auto-drafts** of pitch emails and cover letters, built from a stored portfolio and bio library. Drafts are never sent without my approval.
- **Follow-up rules**, for example a nudge 7 days after sending with no reply.
- **Contact book** of clients, collaborators, journalists and peers, organised by field, with last-contact dates and notes.
- **Weekly digest** of the best new opportunities, delivered at the weekly review instead of drip-fed through the week.
- **Introvert-friendly framing:** events come with a reason to go, someone to talk to, and a topic, rather than just a list.

## 8. Settings and inputs

**Setup happens one room at a time.** Each room starts switched off with a short guided setup inside it: a quick chat with that room's crew member, plus imports. I switch rooms on when I'm ready, so I'm never setting up everything at once. Everything stays editable inside the room afterwards (see section 10).

**Imports and connections**, offered during each room's setup: Contacts, Calendar, Reminders and Health (Apple), Lifesum history (through Health), Trello boards, the existing Starship projects, bank CSV statements, and Photos for the wardrobe.

The sections below list what gets set up. Most of it lives in the relevant room, not a settings page.

**Character sheet (profile)**

- Name, avatar, the life areas I care about, and the type of week I usually have.
- Body stats and build goal, equipment I have access to, and any limits on training.
- Style profile: preferred colours, fits, comfort level, dress codes for work and events.

**Goals and quests**

- **Goals belong to their room.** Finishing JetLance lives in the Studio, a strength target in the Gym, a kilojoule or meal goal in the Kitchen, a family holiday in the Quarters, a freedom milestone in the Vault, and a skill level in the Library.
- The **Bridge shows every goal together** in its Goals and quests panel, along with the next tasks, so there's one place to see and edit everything.
- Each goal breaks down into milestones and then into quests: concrete, completable steps that become tasks and ghost blocks.
- A priority weight on each goal, so the scoring in section 6 knows what matters most this season.
- Goals are set and revisited in the seasonal planning session.

**Habits and routines**

- Like goals, each habit or routine belongs to a room: stretching in the Gym, the kids' bedtime routine in the Quarters, a weekly check-in in the Observatory, practice in the Library.
- Routines are short checklists that run at a set time or trigger (morning, after work, Sunday).
- Habits track gently, with streaks that can pause and no penalties.
- The Bridge highlights whichever habits and routines matter right now, next to the goal tasks.

**Finance tracker (Vault)**

- Set up income streams (BRX salary, Aspect Visuals hourly rate, freelance, Flammington, game sales), budget categories and recurring bills. The Vault room (section 4) holds the day-to-day tracking.
- Set the **freedom target**: the income from outside the day job that would make leaving it possible, and the milestones on the way.
- Tax set-aside percentage for freelance income.
- Input by manual entry or by importing CSV statements from the bank. No bank logins are stored in the app.

**Schedule**

- Day-job days and hours, office vs WFH pattern, commute times.
- Family commitments, protected times, quiet hours.

**Preferences**

- Notification budget, digest times, crew tone defaults.
- Theme, units, and whether Today appears on the lock screen.

**Data and privacy**

- Per-room AI permissions, and what's allowed to go to the cloud tier.
- Export everything (JSON / CSV), backups, and an undo history for every edit the crew makes.

## 9. Integrations

**Apple (the reason the app is native)**

- **HealthKit:** read sleep, steps, workouts, weight and heart rate. Write completed workouts back.
- **EventKit:** read and write Calendar events. Read and write Reminders.
- **WeatherKit:** weather for outfits, training and kids' activities.
- **Photos:** pick photos of clothes for wardrobe setup.
- **Share sheet extension:** send any link, text or photo to the group chat or straight to a room.
- **Widgets and Live Activities:** Today's top three, an active workout or work block.
- **App Intents / Siri / Shortcuts:** "Tell the crew…", "What should I wear?", "Log a workout".
- **Focus filters:** the app goes quiet automatically in Focus modes.
- **Apple Watch (with the Gym, Phase 4):** a companion app for Gym workouts (tick off sets, automatic rest timers), quick actions, notification buttons on the wrist.

**Contacts:** read Apple Contacts for people and birthdays, used across the Quarters, Shuttle and Comms. Everything stays editable in the app, and I can add people manually. App-only details (catch-up rhythm, gift ideas, notes) are stored in the app and never written back to Contacts.

**Other connections**

- Existing Starship data (read-only to begin with) and the Telegram bot.
- Trello (the JetLance board) for project sync.
- Email, for the Scout and invoice tracking.
- Claude API and Ollama for AI tiers 2 and 3.

**Practical note:** I'll want the paid Apple Developer Program to install the app long-term on my own devices and to use services like WeatherKit and push notifications. Building and installing needs Xcode on a Mac (the Mac mini).

## 10. UI and visual style

**Look and feel**

- Big tiles, bold type, a bright signature colour for each room, on a clean dark or light base.
- Rounded cards, generous spacing, one main action per screen.
- Smooth, playful motion that never slows anything down. A chance to use my motion design skills: animated crew avatars (Rive or Lottie) and satisfying feedback when I complete something.
- Sleek and modern, not childish: think a polished game menu, not a kids' app.

**Navigation**

- **The carousel (home screen):** a side-on view, like looking at a fairground carousel, but with rooms instead of horses. The rooms sit around a rotating drum facing outwards. The room at the front is large and fully visible, while rooms either side curve away into perspective and the ones at the back peek over the top or fade behind. A swipe spins the carousel, with a little momentum and a satisfying snap as a room settles at the front.
- **Rooms as little dioramas:** each segment is a small cutaway diorama of the room, abstract but recognisable: weights and a bench in the Gym, a bench and stove in the Kitchen, shelves in the Library, a telescope dome in the Observatory, a big round door on the Vault.
- **Living details:** each room's crew member is visible inside their diorama, doing something in character. Small idle animations, and lighting that follows the time of day (morning light, evening lamps).
- **At a glance:** the room at the front grows a little and shows one or two key things (the next workout, kilojoules left, an overdue invoice). Rooms needing attention glow or show a badge, even from around the ring.
- **The Bridge is the home position:** the carousel opens with the Bridge at the front, and a home button spins it back from anywhere.
- **Tap to enter:** the view zooms into the room, which opens as **cards and modules** for everything that room can do. For example, the Quarters has Kids, My wife, Friends and family, Home, Trips and Life admin modules. Modules can be reordered, added or removed within a room, so it only shows what I actually use.
- **Rooms can be switched on or off and rearranged.** A room that's off shows dark and greyed out on the ring, or is removed completely, whichever I choose. A long-press and drag moves a room around the ring.
- **Settings live in the rooms.** Each room's own setup, goals, habits and preferences are edited inside that room. The global Settings page only holds app-wide things: notifications, AI, privacy, backups, themes.
- **Uncluttered rooms:** each module shows a short summary first, with details one tap deeper.
- **Themes reskin the ring:** a space station by default, swappable for a house cross-section or something else later.
- The group chat is one tap away from anywhere.
- **How it's built:** 2.5D layered illustrations with parallax and Rive animation, which are fast, light and suit my motion design skills. Full 3D (RealityKit) is an option later. Either way the ring has to stay smooth and load instantly, or it defeats the point.

**Search:** one search bar at the top of the Bridge (and through Spotlight on iOS) finds anything: people, projects, goals, tasks, notes, clothes, meals, media, skills and crew chat history. Results are grouped by room.

**Crew presence**

- The room's crew member sits in a bubble in the corner.
- Now and then a speech bubble pops out with a quick suggestion or update, with action buttons right on it.
- Tapping the bubble opens a chat with that member, including the full history of their suggestions.

**Game layer**

- **Light touch, built around finishing goals:** it should feel satisfying, not like playing an actual game. No points spam or daily login rewards.
- Progress bars on goals, milestones and quests. Completing one gets a short, polished animation.
- **Levels** apply to skills (Library) and to the build (Gym), and both are earned through measurable progress.
- **Small rewards for finishing goals:** unlock avatar parts, crew outfits, room themes and colour palettes. Nice extras, never the point.
- The Wins log in the Observatory collects everything I've finished.
- Wardrobe works as a character customiser: tap through tops, bottoms, shoes and layers on an avatar.
- Themes reskin everything: Starship by default, swappable later.

**Accessibility:** support for Dynamic Type, Reduce Motion and high contrast from day one.

**Next design step:** make a small design system (colours per room, type scale, card and bubble components) before building screens.

## 11. Build phases

Each phase ships something usable on my phone before the next one starts.

1. **Phase 0: Foundations.** Data schema, home server, sync, private network access, a read-only bridge to the existing Starship data, the app shell with the Bridge hub and the room ring (placeholder dioramas at first).
2. **Phase 1: Bridge + Navigation + Studio.** Context engine (day types, time of day, tracks), two-way calendar sync with ghost blocks, notifications with action buttons, the avatar builder, the first crew members (Navigator, Project Lead), the group chat, the morning brief, goals and quests on the Bridge, the planning sessions, search, offline mode, backups, the AI spending cap, the rotating room ring with room dioramas (on/off and rearranging), the inbox, habits and routines, and one-room-at-a-time setup with imports.
3. **Phase 2: Shuttle + Comms + Vault.** Opportunity pipeline, contact book, drafts, the content calendar, income streams, freedom milestones, and paid-hours and commission logging. Move the Scout over from Telegram.
4. **Phase 3: Wardrobe.** The first full "AI sets up, code runs it" module: photo tagging, the outfit engine, the customiser view, weather.
5. **Phase 4: Gym + Kitchen + Wellbeing.** HealthKit, the Apple Watch workout app, the training planner, the kilojoule tracker, and the Observatory with the Wellbeing Officer.
6. **Phase 5: Quarters + Rec Room + Library.** All the Quarters sections (including trips), Now Playing, the Library and skills tree, plus goal rewards across every room.
7. **Phase 6: Polish and expansion.** Mac app, widgets, Siri. Starship cutover once the cutover criteria in section 2 are met.

**Interim:** until the Kitchen is built, Lifesum data comes in through Apple Health.

**Working with Claude**

- This doc is the source of truth. The repo gets a CLAUDE.md that summarises it, plus a decisions log.
- One phase at a time, each with a short spec and acceptance checklist written before any code.
- Automated tests for every rules engine, since daily use depends on them.
- Keep AI calls behind one routing service, so tiers and models can be swapped without touching the app.

## 12. Feature parking lot and open questions

**Parking lot (good ideas, not yet scheduled)**

- Packing lists for one-off events (not just trips), generated from the weather and the event.
- "Boss fights": big deadlines shown as boss battles with a health bar of remaining tasks.
- Seasonal wardrobe rotation and declutter suggestions.
- Voice or hands-free mode: not needed for now (I type on the train).
- Second child: the Kids section is already ready for another profile; no other features needed yet.

**Open questions**

- App name, and whether the Starship theme stays the default.
- Does my iPhone support Apple Intelligence (needed for tier 1)? If not, tier 1 falls back to the home server.
- Partly decided: the phone keeps a full copy (offline first) and syncs with the server, with backups as in section 2. Still to decide: which copy wins if the two disagree.
- How the build is measured: tape measurements and lifts only, or occasional progress photos too?
- Decided: designed for me only for now. Later, a version for my wife with her own account, linked to mine for shared tracking (the data model is ready for this, see section 2).
- Does Telegram stay on as an extra channel after cutover?
- Is a future product version likely? If so, it affects the architecture early (accounts, multi-user).
