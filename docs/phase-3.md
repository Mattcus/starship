# Phase 3 — Wardrobe: "what do I wear today?"

**Goal:** the first full "AI sets up, plain code runs it" room. Marcus photographs his clothes once. The AI tags each piece once. From then on, a rules engine with no AI picks each day's outfit from the weather, the day type, the day's events, the season, comfort and what he's worn lately. The Wardrobe works like a character customiser: tap through tops, bottoms, shoes and layers.

**Built while we wait for the paid developer account.** As in Phases 1 and 2, everything is built and checked in the simulator against the preview server. Anything that needs the paid account or the real phone goes on `docs/needs-paid-account.md` (slice G here). Each slice is its own branch and pull request, merged only when Marcus approves.

**Already there (reuse, don't rebuild):**
- the day type and time-of-day segments (`/api/v2/context`), and the calendar with its event tags (Navigation);
- the Wardrobe room in the carousel (dimmed today). Switching it on brings the Stylist, Sasha, aboard automatically (D16);
- the crew chat with approvals, the suggestion budget and the Claude spending caps (`ai.py`);
- the Bridge's Now card and the morning brief.

**Live data today:** no wardrobe data at all. The room starts empty and fills up as Marcus adds clothes.

**Out of scope:**
- shopping and prices (the Quartermaster's budget check comes with a later Vault pass);
- packing lists for trips (Phase 5, Quarters) and one-off events (later);
- seasonal rotation and declutter suggestions (later);
- crew outfits and unlockable avatar parts (Phase 5 rewards);
- final diorama art.

## Slices, in build order

### A. The closet catalogue (no AI)
1. **Wardrobe items.** Each piece has a name, a photo, a layer (top, bottom, one-piece, outer layer, shoes, accessory), a category (t-shirt, shirt, jumper, jeans, trousers, shorts, jacket, sneakers, boots …), its colours, its warmth (1 light – 5 heavy), its formality (1 lounge – 5 formal), whether it's rain-friendly, the seasons it suits, comfort (1–5), and favourite.
2. **Add on the phone.** Take a photo or pick one from Photos (the iOS photo picker, which needs no extra permission). The photo is shrunk on the phone and stored on the server under `backend/media/wardrobe/` (outside git, included in backups). Marcus fills in the tags himself, or leaves them for the AI (slice B).
3. **Closet view.** A grid by layer, with filters (layer, colour, season, available). Long-press to edit, mark as in the wash, lent out or needing repair, or remove. Removing hides a piece; its wear history stays.
4. **Works offline.** Adding, editing and marking as in the wash save on the phone and sync later; photos upload when the ship is reachable.
5. **`GET /api/v2/wardrobe`** returns the closet, today's pick and the wishlist in one request.

### B. Tagging once with the AI
6. **Tag from the photo.** When a photo arrives untagged, the Stylist suggests a name, layer, category, colours, warmth, formality, rain-friendliness and seasons. This is a single Claude call per item (a photo plus a fixed form to fill in), inside the existing daily, monthly and US$ caps, run in the background, never while Marcus waits. If the home model can read photos, it's tried first.
7. **Marcus confirms.** New tags show as "suggested" with a tick to accept, and every field can be changed. Nothing is used by the outfit engine until he's accepted it or edited it himself.
8. **Caps reached or no AI:** the item stays "needs tags" and Marcus fills them in; nothing else waits on it.

### C. Weather (server, rules only)
9. **Today's forecast for Melbourne:** high, low, the chance of rain, wind, and the feels-like temperature at the morning and evening commute. It's fetched once each morning (and on demand at most once an hour) by the server and cached, so screens never wait on it.
10. **Source:** Open-Meteo (free, no key). Only Melbourne's rough location is sent, never anything about Marcus. Apple's WeatherKit needs the paid account, so it may replace this later (on the paid-account list).
11. **No weather?** The engine falls back to the season and the last forecast it has, and says so.
12. The forecast is shared: the Bridge, the morning brief and later rooms (Gym, Quarters) can read it from `GET /api/v2/weather`.

### D. The outfit engine (no AI)
13. **Inputs:** the forecast (warmth needed for the coldest part of the day he's out, and rain), the day type (office, work from home, day off, family, show or rehearsal, sick), the day's events and their dress level (an event can be tagged casual, smart casual, smart or formal; a few calendar roles have a default), the season, comfort, what's available (not in the wash, lent or in repair), and recent wears (a piece worn in the last few days ranks lower).
14. **Rules:** one top and one bottom (or a one-piece) and shoes, plus an outer layer when it's cold or wet. Formality fits the day's dressiest event. Colours that clash are avoided using a small, fixed colour table. Favourites and comfortable pieces get a nudge; a sick or low-energy day goes comfort first.
15. **The pick plus two alternatives,** each with a one-line reason ("Cold start, 30% rain: jacket on").
16. **Stylist's rules are plain data.** Weights and preferences (for example "dark colours" and "comfort first") are stored as rules the engine reads. The Stylist can propose changes to them in chat; nothing changes until Marcus approves the card.
17. **Tests:** a table of example days (weather, day type, events, closet) with the expected pick.

### E. The customiser view and wearing it
18. **Character customiser.** Marcus's avatar with today's pick on it as stacked photo cut-outs (outer layer, top, bottom, shoes). Swipe each layer to try another piece; the reason and any warnings update straight away ("light for 9° this morning").
19. **"Wearing this"** in one tap logs the outfit to wear history, which feeds the recent-wears rule. Outfits Marcus likes can be saved and named, and saved outfits are offered first when they fit the day.
20. **On the Bridge:** in the morning segment, the Now card shows today's pick with "Wearing this" and "Change". An event that's dressier than usual brings "Smart dinner tonight: here's a look" as an event prep card, inside the suggestion budget.

### F. Wishlist and gaps
21. **Wishlist.** Add a piece he wants (name, link, a note). No prices or buying in this phase.
22. **Gap finder (rules, no AI).** For example: no rain-friendly outer layer, no formal shoes, or under three tops warm enough for winter. Gaps show in the Wardrobe with "Add to wishlist". The Stylist can mention them in chat.

### G. Needs the paid developer account or the real phone (last; goes on the paid-account list)
23. **WeatherKit** in place of Open-Meteo, if Marcus wants it.
24. **Taking photos with the real camera** and how the cut-outs look on the phone.
25. **A morning outfit notification** with "Wearing this" and "Change" buttons, using the Phase 1 push work.

## Data changes (all additive)
- New tables: `wardrobeitem`, `wearlog` (what was worn on which day, with the outfit), `outfit` (saved outfits), `wishlistitem`, `stylerule` (the engine's weights and preferences), and `weathercache`.
- A nullable `dress_level` on calendar events and calendar roles.
- Photos live in `backend/media/wardrobe/`, which is never committed and is copied by the backup job.
- The live database is backed up before each merge, and `docs/data-model.md` documents every change. Nothing is renamed or dropped.

## Acceptance checklist (Marcus ticks these on his phone)

- [ ] I can add clothes from a photo, and the Stylist tags them for me to check.
- [ ] I can mark things as in the wash, lent or needing repair, and remove them, even offline.
- [ ] Each morning there's an outfit pick that fits the weather and my day, with two alternatives and a reason.
- [ ] I can swipe through layers on my avatar and log "Wearing this" in one tap.
- [ ] A dressier event brings a look for it, inside my daily budget.
- [ ] I can save outfits I like and they come up first when they fit.
- [ ] The Wardrobe shows my gaps and I can keep a wishlist.
- [ ] The Stylist can suggest changes to how outfits are picked, and nothing changes until I approve.
- [ ] The web app and widget still work.

## Definition of done
- Every slice is merged after Marcus approves its pull request.
- All tests pass, apart from the known date-dependent ones.
- The live server is backed up before, and restarted after, each merge.
- `docs/status.md`, `docs/data-model.md` and `docs/needs-paid-account.md` are updated.
