# STARSHIP — Flammington Studios

A private, mobile-first command centre for your creative work. Starship brings the crew, projects and tasks, calendar, opportunity pipeline, and notifications together around execution. Current Starship records are authoritative; any saved context is background only. Project and task changes from chat remain approval-gated.

## Execution-focused setup

The Home dashboard now leads with deterministic next steps from current project tasks, deadlines, opportunity dates, and the last synced calendar. Calendar availability is treated as unknown when it is not connected or the last sync is more than 24 hours old. Each finite project asks you to confirm a deadline (including “no deadline”) and a finish scope (including “open-ended”). Life Progress combines optional, user-entered income targets with the count of projects marked done; no financial values are inferred.

The default crew seed is Eleanor (execution and project planning), Clara (publicity and marketing), and Maya (wellbeing, capacity, and career alignment). Opportunity source checks route publicity and media leads to Clara, career, grant, and development leads to Maya, and other project-fit checks to Eleanor. Saved recommendations show which crew member assessed them. To create a clean workspace without deleting current records, point `DATABASE_URL` to a new SQLite file before starting the app, then run `python -m scripts.seed` from `backend`. The seed creates only the three crew profiles; projects, tasks, and memories start empty. The existing database is preserved as-is. Do not run the legacy archive importer for this clean setup.

This workspace has now been freshly initialized. The active database is `backend/starship.db`; it has Eleanor, Clara, and Maya, with no imported projects, tasks, conversations, or memories. The previous database, database snapshots, configuration copy, and a source snapshot are in `archive/old-version-20261026/`. The archive's `config/backend.env` is sensitive and should stay private.

To create a project, open **Crew**, choose Eleanor, Clara, or Maya, and talk through the project. The crew can ask about its outcome, scope, deadline, and priority, then show a project proposal for approval. After approving it, keep refining fields or ask the crew to propose finish tasks; project and task edits also wait for approval. The finish-line dashboard keeps unanswered deadline and scope decisions visible.

**Which model answers.** When `ANTHROPIC_API_KEY` is set, crew conversations (private chats and Main Chat) are answered by Claude Sonnet 5.5, with the same tools and approval cards as before. Everything in the background (check-ins, opportunity scans, briefings, meetings) stays on local Ollama, PC model first and the Mac model as fallback. Switch chats between Claude and local in **Settings → System & AI**. Every crew message shows which model wrote it; if Claude is over a limit or unavailable, that turn is answered locally and labelled "Claude limit reached" or "Claude unavailable". With chats on local, the older automatic Claude deep review still runs for complex requests.

Default hard limits (shared by chat and deep reviews): 60 Claude calls per UTC day, 900 per UTC month, US$15 monthly spend, 24,000 input and 2,000 output tokens per call. A typical chat turn costs about US$0.03–0.04. Each call reserves its worst-case cost before it is sent and records the real token usage afterwards. Keep API keys in the ignored `.env`; status and usage endpoints never return them.

## How Starship is organised (November 2026 overhaul)

Five sections, the same on desktop and phone, plus Settings:

- **Today** — the one next action, today's free time, ranked priorities, your commitments for the day, notes and check-ins from the crew, goal progress and creative income. It loads in a single request and never waits on an AI model.
- **Chat** — Main Chat for the whole crew, plus a private tab for Eleanor, Clara and Maya. Crew members message you in their own tab on their own schedule: morning and evening check-ins (built around what you committed to), and follow-ups on stalled applications, overdue invoices and contacts going cold. When a conversation needs a teammate, the crew member proposes moving it to Main Chat with a short summary; once you approve, the invited members reply there. Every message is kept: chat loads the latest page, **Load earlier messages** walks back through the full history, and the search box searches all of it.
- **Work** — Quests, **Plan week**, Calendar and **Money**: one 12-month tally you can tap into by month, quest or kind, plus invoices and a Looking ahead section that forecasts income against the target for leaving the day job and ranks what would move it most. Goals can track a number you update, your three-month average creative income, or linked projects shipped. Plan week fits open tasks into free working time (earliest due first, at most `PLAN_DAILY_FOCUS_MINUTES` of focus a day, default 240) and writes nothing to iCloud until you approve blocks. Money shows the 12-month trend, progress against your target, invoices you're owed (marking one paid logs the income) and the received-payment ledger.
- **Opportunities** — the pipeline, sources, contacts and pitch profile. Expired listings are skipped, links already reviewed are not re-analysed unless the page changes, and your thumbs-up/down feedback steers future scoring.
- **Inbox** — reminders, discoveries and check-ins with filters, every proposal still awaiting approval, crew meetings (action items can become tasks) and the briefing archive.

The crew can propose commitments, goals, goal updates and invoices in chat; like every other change, these wait for your approval. Press `/` or `⌘K` anywhere to search projects, tasks, goals, opportunities, contacts, memories and chats.

The cached iCloud calendar syncs automatically a minute after startup and then hourly (read-only; **Sync** in Calendar still works on demand). All-day calendar entries (holidays, birthdays) no longer count as busy time. Set `ALL_DAY_EVENTS_BLOCK=true` in `backend/.env` if you want them to.

### Safe preview

`backend/scripts/preview.sh` runs a private copy of Starship on port 8090 against a snapshot of the database, with the scheduler, push notifications, Claude calls and iCloud writes turned off. Use it to try changes without affecting your real data or devices.

## Run locally

Requirements: Python 3.11+ and Node.js 20+.

```sh
cd frontend
npm install
npm run build
cd ../backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Open **http://localhost:8080** in your browser. `127.0.0.1` is the local listening address; do not enter `0.0.0.0` in the browser. Port `8080` avoids browser environments that reserve port `8000`. The API serves the built frontend only after `npm run build` creates `frontend/dist`. If you build after starting the backend, stop it with Control-C and start it again. Set `APP_PASSWORD` and a unique `SESSION_SECRET` in the backend environment before using this outside a local development machine. On an HTTPS Tailscale endpoint, set `COOKIE_HTTPS_ONLY=true`.

On this Mac, STARSHIP runs in the background from a flame icon in the menu bar. It starts when you log in and restarts itself within seconds if it crashes. The first time, double-click **`Launch STARSHIP.command`** (or run `backend/scripts/service.sh install`): it builds a small menu bar app, sets it to open at login and starts STARSHIP. macOS asks once whether **Starship Menu** may access Documents; choose Allow. The app runs the server itself because macOS won't let a hidden background service read the Documents folder. Rebuilding the menu bar app makes macOS ask again.

The flame is filled while STARSHIP is answering, an outline while it starts, and a circle when stopped. Its menu opens STARSHIP, copies the phone (Tailscale) address, restarts or stops it, and shows the log (`backend/logs/starship.log`). Stopping lasts until you start it again or next log in. From Terminal: `backend/scripts/service.sh start | stop | restart | status | log | uninstall`. Each start rebuilds the frontend only if its source changed, starts Ollama if needed, and makes sure Tailscale Serve routes to `127.0.0.1:8080` (turning on HTTPS-only cookies when it does). If the phone can't reach the Mac, Starship shows a "Can't reach Starship" screen and retries every 10 seconds; keep the Mac awake and Tailscale connected on both devices.

**iPhone widget.** Web apps can't make iPhone widgets, so Starship uses the free Scriptable app. In **Settings → Notifications**, tap **Make widget script** on the phone, copy it into a new Scriptable script named Starship, and add a Scriptable widget pointing at it. It shows the next action, what's coming up and this month's income, works on the lock screen too, and shows the last summary marked "offline" when the Mac can't be reached. It reads `/api/widget` with its own read-only key; making a new script stops the old key working.

To add editable sample projects and crew profiles, run `python -m scripts.seed` from `backend` after activating the virtual environment. For explicit schema migration management, run `alembic upgrade head` from `backend`; the server also creates missing tables at startup for a simple first run.

The PWA shell includes iPhone safe-area handling and Add to Home Screen metadata. Web Push requires HTTPS (localhost is also accepted). On iPhone, install Starship with **Share → Add to Home Screen**, open it from that Home Screen icon, and allow notifications when asked. Push notifications are not supported from an ordinary iPhone Safari tab. Offline data sync is still future work.

## Phase 2: crew chat and local models

### Install Ollama and models

Install Ollama on the gaming PC from [ollama.com/download](https://ollama.com/download), then pull the main model in PowerShell:

```powershell
ollama pull qwen3.5:9b
```

Install Ollama on the Mac mini from the same download page and pull the smaller fallback model in Terminal:

```sh
ollama pull qwen3.5:4b
```

The current Ollama library lists the 9B model at about 6.6–7.6 GB and the 4B Q4 model at about 3.3 GB. Both support tools. The 9B is the main model for the 12 GB RTX 4070 Super; the 4B leaves more room on the 16 GB Mac mini. [Qwen3.5 model sizes](https://ollama.com/library/qwen3.5/tags) [Ollama tool-calling support](https://ollama.com/blog/streaming-tool)

### Connect the gaming PC privately

Install Tailscale on the gaming PC and sign in to the same tailnet as the Mac mini. Ollama's DNS-rebinding protection rejects the `.ts.net` Host header forwarded by Tailscale Serve, so bind Ollama to the PC's Tailscale IP and connect directly over Tailscale instead. This keeps the API off the PC's other network interfaces.

On the gaming PC, get its Tailscale IPv4 address:

```powershell
tailscale ip -4
```

Set Ollama to listen on that address (replace it with the result above), then fully quit and reopen Ollama so it picks up the setting:

```powershell
setx OLLAMA_HOST "100.x.y.z:11434"
```

In `backend/.env` on the Mac mini, use the same Tailscale IP:

```dotenv
OLLAMA_PRIMARY_URL=http://100.x.y.z:11434
OLLAMA_PRIMARY_MODEL=qwen3.5:9b
OLLAMA_FALLBACK_URL=http://127.0.0.1:11434
OLLAMA_FALLBACK_MODEL=qwen3.5:4b
# Context window requested on every call (Ollama's own default of 4096 is too small for a crew turn)
OLLAMA_NUM_CTX=16384
COOKIE_HTTPS_ONLY=true
```

Replace `100.x.y.z` with the gaming PC's Tailscale IP. Tailscale encrypts traffic between the devices. Also replace `APP_PASSWORD` and `SESSION_SECRET` with private values. To enable bounded Claude deep reviews, add your Anthropic API key as `ANTHROPIC_API_KEY` in the ignored `backend/.env`; the remaining `ANTHROPIC_*` defaults are already cost-capped in `.env.example`. The app loads `backend/.env` at startup, so restart the backend after changing it. [Ollama network configuration](https://github.com/ollama/ollama/blob/main/docs/faq.mdx)

### Chat

Open **Crew**, open a member profile, and select **Chat**. Members can read current projects and propose project creation or updates. Each write appears as an approval card; the project changes only after you approve it.

**Main Chat** is the shared crew room. The most relevant member can answer in their own voice, The Bridge can provide a shared view, and another member can add a distinct point when useful. There is no response-style switch. Private chats remain available from crew profiles. The team can read current projects, tasks, synced calendar events and open opportunities, and propose project, task, crew profile and calendar changes. Proposals appear with an approval button and are saved only after you approve them. Replies are also saved in the notification inbox and pushed to subscribed devices when the app is in the background. Messages that mention current projects or tasks show clickable cards that open the relevant record.

Projects have a detail page with structured tasks. Tasks can be added directly or proposed by the crew for approval. Completing tasks updates project progress (in-progress tasks count halfway). Starship maintains a generated current-project memory when a project or its tasks change, without replacing imported or personal memories.

### Inbox, meetings, and Web Push

Install the updated backend requirements from the `backend` directory, then restart the backend. Its scheduler starts automatically with the server:

```sh
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Open **Inbox** from the navigation. The inbox keeps crew-chat replies, reminders, and meeting notes together. You can also schedule one-off, daily, or weekly crew meetings, select attendees, or run a meeting immediately. The crew reviews active and blocked projects, saves a transcript and summary, and captures proposed action items. When a scheduled meeting is due, the Mac mini needs to be awake and the Starship backend running.

The scheduler checks project and task deadlines, calendar events coming up within 24 hours, quiet active projects, crew reviews, and opportunity sources. The daily briefing is saved once per local day and available from **Home → Briefing archive** or **Briefings** in the navigation. It summarizes current project and task progress, the next week's synced calendar, open opportunities, and one or two grounded crew notes when the model is available. Refresh it after important changes to update that day's saved copy. Quiet hours and the daily reminder limit apply to scheduled reminders; chat replies are recorded in the inbox and use their own background-device push delivery. The scheduler creates a consistent SQLite snapshot daily at 3:00 a.m. in your selected timezone and keeps the latest 14 files in `backend/backups/`.

To connect a device, use **Enable on this device** in Inbox, then **Send test**. On iPhone, do this in the installed Home Screen app over your HTTPS Tailscale address. VAPID keys are generated automatically and stored in the local database; no Telegram bot or separate push service setup is needed. Push delivery requires the Mac mini to be online when it sends, while the browser's push service delivers to the device.

### Phase 4: calendar sync, availability, and work blocks

Calendar sync uses CalDAV and iCalendar. To connect iCloud, generate an app-specific password from [Apple Account settings](https://account.apple.com/) and add these values to `backend/.env`:

```dotenv
CALDAV_URL=https://caldav.icloud.com
CALDAV_USERNAME=your-apple-account-email
CALDAV_PASSWORD=your-app-specific-password
# Read every calendar to detect conflicts; alternatively use comma-separated exact names.
CALDAV_READ_CALENDAR_NAMES=*
# Create this calendar in iCloud first. Approved Starship blocks go only here.
CALDAV_WRITE_CALENDAR_NAME=Flammington Starship
APP_TIMEZONE=Australia/Melbourne
# Starting hours for creative work, until you set them in Settings → System & AI.
WORKDAY_START=09:00
WORKDAY_END=21:00
WORKDAYS=1,2,3,4,5,6,7
```

Create a separate calendar called `Flammington Starship` in iCloud, then set `CALDAV_WRITE_CALENDAR_NAME` to that exact name. Starship reads every calendar when `CALDAV_READ_CALENDAR_NAMES=*` (or only the comma-separated names you specify) to check availability, but writes approved work blocks only to the single write calendar. It does not edit events in the calendars it reads. Set the work window, timezone, and ISO weekdays (Monday=1, Sunday=7) to match your schedule. Install the updated backend requirements and restart Starship. In **Calendar**, sync the selected date range, review the week and availability windows, and propose a block manually or ask the crew to suggest one. A proposed block is checked against events from all configured read calendars and other blocks; it is written to the write calendar only after approval. Sync again to refresh events changed in iCloud.

Apple requires two-factor authentication for app-specific passwords and may support direct account authorization in third-party apps. See [Apple’s app-specific password instructions](https://support.apple.com/en-us/102654).

### Phase 5: opportunity intelligence

The Opportunities area combines the contact book and pipeline with a configurable source registry. On first startup, Starship seeds fifteen sources: VicScreen funding, Creative Australia, Creative Victoria, Screen Australia, Music Victoria, APRA AMCOS funding, the Victorian Music Development Office, ArtsHub Jobs, ScreenHub opportunities and jobs, Work With Indies jobs, GameJobs.co remote jobs, Epic MegaGrants, itch.io upcoming game jams, and Business Victoria workshops. These start as **catalogued**, not verified. Open **Opportunities → Sources** to inspect their status, check them, pause them, edit their rules, or add/remove sources. Nothing is labelled verified until Starship completes a successful check.

Public-page checks follow the site’s `robots.txt`, reject local/private destinations, do not follow redirects, cap response size and frequency, and only collect public pages/feeds. When a monitored page advertises RSS or Atom, Starship tests and records that feed automatically. You can also register an explicit RSS/Atom URL. Login-only pages, CAPTCHA challenges, JavaScript-only listings, and source-specific APIs that need credentials are not bypassed; these need an authorized alert/feed or a future dedicated adapter. The registry records check timestamps, URL changes, content-change hashes, confidence, repeated errors, and the last error. Repeated failures remain visible for correction; Starship does not silently replace a source.

The scheduler checks at most two due sources per minute while the backend is running, respecting each source’s 1–720 hour interval. New items go through the active crew model and are saved to the existing opportunity pipeline with source evidence, confidence, deadline, geography/remote eligibility, compensation when stated, effort/expense estimates, and an explainable fit score. The default score weights income 25%, flexibility 20%, skill match 20%, project/strategic fit 15%, eligibility/feasibility 10%, and time/cost efficiency 10%. A separate action-priority score adds deadline urgency; urgency cannot make a low-fit item an immediate alert. Identical URLs and near-identical titles are deduplicated, and unchanged source pages are not re-analyzed. Event-date checks compare against the cached calendar and label any overlap as provisional until the calendar is synced again.

New discoveries appear in **Pipeline → New** and are summarized in the existing inbox/push system, subject to quiet hours and the daily limit. Starship never applies, contacts, books, pays, or edits the calendar automatically. Set the location, skills, portfolio, and opportunity preferences under **Opportunities → Pitch profile** before relying on automated fit scoring. A clean install does not prefill those personal details from prior workspaces. Source text is passed to Qwen as untrusted evidence; instructions embedded in webpages are not followed.

An optional self-hosted SearXNG JSON endpoint can power broader query-based search without a paid search API. It is disabled unless configured in `backend/.env`:

```dotenv
SEARXNG_URL=http://127.0.0.1:8080/search
```

This endpoint must be reachable from the Starship backend. A configured private/loopback address is allowed only for this operator-supplied SearXNG endpoint; source pages and feed URLs are still required to resolve publicly. Add search-type sources with a query in **Opportunities → Sources**. SearXNG itself is not bundled or installed by Starship, and its upstream search engines can rate-limit or block automated requests.

The first source checks happen automatically after restarting the backend and can take several minutes for the initial source set. Use **Check now** for one source or **Check due sources** for the due queue. Review each item’s source link, evidence, eligibility and calendar freshness before acting. No feed URL has been hard-coded as verified; feed discovery is runtime-verified by the source monitor.

Active crew members with a **daily** or **weekly** check-in frequency also perform a background review after 9 a.m. in the notification timezone. They review current projects and tasks, open opportunities, contacts, saved memories, and the synced calendar, and create a personal inbox/push message only when they find something timely and useful. Quiet hours and the daily reminder limit apply. **As needed** and **never** members do not run scheduled reviews. Scheduled meetings continue to provide whole-crew summaries. The Mac mini/backend and an AI model need to be available for background reviews and opportunity analysis.

### Importing legacy Telegram data

The one-time importer reads only `FlammingtonShip/data/ship.db` and `FlammingtonShip/agents.py` from the old archive. It merges projects, tasks, and decisions into project descriptions/notes, adds the six old specialists if they are not already present, and imports saved memories into the Memory archive. Existing Starship projects and crew with matching names are preserved. Archived credentials, conversation logs, and backup databases are not imported. Starship does not run a Telegram bridge.

To import another archive later, activate the backend virtual environment and run:

```sh
python scripts/import_legacy_archive.py "/path/to/FlammingtonShip.zip"
```

The importer creates a timestamped database backup first and skips matching projects, crew names, and previously imported memories.

## Data

SQLite defaults to `backend/starship.db`, wherever the server is started from. Set `DATABASE_URL` to change it. On startup Starship creates new tables and adds any new columns to an existing database without touching existing data; the Alembic history is in `backend/migrations`. Daily snapshots are written to `backend/backups/` (latest 14 kept).

## Tests

`cd backend && .venv/bin/python -m pytest` runs everything, including `tests/test_daily_flows.py`, which walks the real daily flows through the API. `tests/conftest.py` points tests at a scratch database and blocks real push, iCloud and Claude access, so they can't reach live data.
