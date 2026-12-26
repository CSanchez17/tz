# Developer guide

How to run, change, test and connect to Traderz. What each feature does is in [FEATURES.md](FEATURES.md), the design of the
engine, pipeline and database in [ARCHITECTURE.md](ARCHITECTURE.md).

## Contents

- [Run it](#run-it)
- [How a request travels](#how-a-request-travels)
- [Where to change what](#where-to-change-what)
- [Add a feature](#add-a-feature)
- [Background jobs](#background-jobs)
- [Settings that change behaviour](#settings-that-change-behaviour)
- [AI assistants (MCP)](#ai-assistants-mcp)
- [Search engines and AI search](#search-engines-and-ai-search)
- [Test](#test)
- [Deploy and roll back](#deploy-and-roll-back)

## Run it

| Way | Command | Address |
| :--- | :--- | :--- |
| Docker, as in daily use | `redeploy.bat` or `./redeploy.sh` | http://localhost:8500 |
| Backend with demo data, no keys | see [quick start](../README.md#quick-start-demo-data-no-keys) | http://localhost:8500 |
| Frontend with live reload | `cd frontend && npm run dev` | http://localhost:8501, sends `/api` to 8500 |
| REST API reference | the running app | http://localhost:8500/docs |

`DATA_MODE=demo` uses made-up prices and `DEMO_NOW` stops the clock, so results repeat. Ports 8500 to 8599 are reserved for
this app.

## How a request travels

```mermaid
flowchart LR
    B["Browser<br/>dashboard"] -->|"/api/*"| MW
    X["Crawler"] -->|"/robots.txt, /sitemap.xml,<br/>/, /track-record"| WEB["web.py"]
    A["AI assistant"] -->|"/mcp"| MCP["mcp_server.py<br/>host and origin check"]
    MCP -->|"in-process call"| MW
    MW["Middleware in main.py<br/>AUTH_MODE=on: session and origin check"] --> R["Routes<br/>main.py · auth.py · admin.py"]
    R --> S["services/<br/>prices, news, positions"]
    S --> C["core/<br/>pure calculations"]
    S --> E["Price and news sources"]
    R --> DB[("PostgreSQL")]
    S --> DB
    WEB --> R
```

- New signals and changes reach open dashboards over the WebSocket `/api/ws` (`realtime.py`).
- `core/` has no network or database access, so its rules can be tested and backtested alone.
- With `AUTH_MODE=off` every request runs as the built-in owner account; routes get the user from `current_user_id`.
- Run one uvicorn worker: the scan lock, the watchlist cache and the WebSocket clients live in memory.

## Where to change what

| Change | Place |
| :--- | :--- |
| A calculation or trading rule | `backend/app/core/`, then the table in [ARCHITECTURE §5](ARCHITECTURE.md#5-playbook-implemented-in-coreplaybookpy) |
| A data source, position, alert | `backend/app/services/` |
| A REST route | `backend/app/main.py` |
| A setting | `backend/app/config.py` and `.env.example` |
| A database table or column | `backend/app/db/models.py` plus a migration in `backend/app/db/migrations/versions/` |
| A card or tab | `frontend/src/components/`; API types in `frontend/src/api.ts` |
| A tool for AI assistants | `backend/app/mcp_server.py` |
| Page title, description, crawler rules | `backend/app/web.py` |

The file behind each feature is listed in [FEATURES](FEATURES.md#where-the-code-is).

## Add a feature

```mermaid
flowchart LR
    A["core/<br/>calculation"] --> B["services/<br/>data"] --> C["main.py<br/>route"] --> D["api.ts and<br/>component"] --> E["e2e spec"] --> F["FEATURES.md"]
    B -. "new column" .-> M["models.py and<br/>migration"]
```

- Migrations are numbered (`0017_...`), run at every app start and must keep existing data. They have to work on
  PostgreSQL and SQLite, because the tests use SQLite.
- Routes about one symbol check it with `_known(symbol, uid)`; data of a user is always filtered by `user_id`.
- Handle a price source that is down: `SourceDown` becomes status 503, saved prices are marked `stale`.
- Rules on trial are listed in `ON_TRIAL` in `main.py` and stay out of the advice and the public track record.

## Background jobs

They run inside the app when `SCHEDULER_ENABLED=true` and are registered in `start_scheduler()` in `backend/app/scanner.py`. The
timetable is in [FEATURES](FEATURES.md#what-runs-when); update it there when you add a job.

## Settings that change behaviour

Settings come from `backend/.env`; every one is explained in [.env.example](../.env.example). These switch whole parts on or off:

| Setting | Default | Effect |
| :--- | :--- | :--- |
| `DATA_MODE` | `live` | `demo`: made-up prices, no keys |
| `AUTH_MODE` | `off` | `on`: everyone signs in, own data per user, `/mcp` is off ([USER_MANAGEMENT](USER_MANAGEMENT.md)) |
| `SEARCH_INDEXING` | `false` | `true`: crawlers may list the start page and the track record |
| `PUBLIC_URL` | `http://localhost:8500` | Links in emails and the sitemap; its host name may also reach `/mcp` |
| `PERSONAL_ADVICE` | `true` | `false`: no advice about own positions, for an edition other people use |

## AI assistants (MCP)

The [Model Context Protocol](https://modelcontextprotocol.io) lets an AI assistant call tools of another program. The running app
is such a server at `http://localhost:8500/mcp` (Streamable HTTP, stateless).

```mermaid
sequenceDiagram
    participant U as You
    participant A as Assistant
    participant M as Traderz /mcp
    participant R as REST API
    A->>M: tools/list
    M-->>A: 8 read-only tools
    U->>A: What does Traderz say about my watchlist?
    A->>M: tools/call watchlist_overview
    M->>R: GET /api/analysis
    R-->>M: advice per asset
    M-->>A: advice, prices that change it, date
    A-->>U: Answer
```

### Connect

Add an MCP server in the assistant's settings, once per PC:

| Field | Value |
| :--- | :--- |
| Name | `traderz` |
| Transport | HTTP (also called Streamable HTTP) |
| URL | `http://localhost:8500/mcp` |
| Sign-in | none |

Services that connect from the
internet cannot reach a localhost address.

### Tools

| Tool | Input | Answer | REST route |
| :--- | :--- | :--- | :--- |
| `watchlist_overview` | | Advice, last close and switching prices of every asset | `/api/analysis` |
| `asset_summary` | `symbol` | What to do and why, support, resistance, chart events | `/api/brief`, `/api/chart-read` |
| `asset_news` | `symbol` | Headlines and filings, marked good, bad or neutral | `/api/news` |
| `hourly_setups` | `limit` (20) | Experimental 1-hour setups with result so far | `/api/signals` |
| `market_state` | | Market regime and mood | `/api/regime`, `/api/mood` |
| `coming_events` | `days` (30) | Results, Fed, releases, expiries, holidays | `/api/events` |
| `portfolio` | | Positions, profit or loss, exit plan, weights | `/api/positions` |
| `track_record` | | How past alerts ended | `/api/track-record` |

### Safety

- No tool changes data or places an order.
- What a tool returns, the portfolio included, goes to the AI service behind the assistant.
- Requests must be addressed to localhost or the host in `PUBLIC_URL` (otherwise status 421). Requests sent by other websites are
  refused (403).
- There is no sign-in on `/mcp`, so it exists only with `AUTH_MODE=off`. An edition with accounts would need OAuth first.

### Add a tool

Add an `async` function with `@server.tool(annotations=READ_ONLY)` in `build()` and call the REST route with `get(...)`. The docstring
is what the assistant reads to choose the tool. Keep the answer small, and add the name to `frontend/e2e/25-search-and-mcp.spec.ts`.

Quick check without an assistant (WSL or Linux):

```bash
curl -s http://localhost:8500/mcp -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"market_state","arguments":{}}}'
```

## Search engines and AI search

```mermaid
flowchart TD
    Q{"SEARCH_INDEXING"} -- "false (default)" --> P["robots.txt: Disallow everything<br/>pages: noindex<br/>no sitemap"]
    Q -- "true" --> W["robots.txt: API and docs closed<br/>sitemap.xml: 2 pages<br/>canonical address per page"]
    W --> S["/ start page"]
    W --> T["/track-record<br/>results by strategy as plain HTML"]
```

- The dashboard is built in the browser, and most AI crawlers do not run JavaScript. The track record is therefore also sent as
  plain HTML until the page has loaded.
- There is no `llms.txt` and no special markup for AI:
  [Google ignores such files and asks for no extra markup](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide).
- A new public page needs an entry in `PAGES` and a route in `web.py`; the sitemap follows by itself.
- Missing for a public site: domain, hosting, a landing page, and the legal steps in [MONETIZATION.md](MONETIZATION.md).

## Test

| What | Command |
| :--- | :--- |
| Everything, only Docker needed | `test.bat` or `./test.sh` |
| Backend | `cd backend && pytest -q` |
| Interface and API | `cd frontend && npm run test:e2e` |
| One spec, after `npm run build` | `cd frontend && npx playwright test e2e/25-search-and-mcp.spec.ts` |

Playwright starts two demo servers: port 8503 without sign-in and port 8504 with `AUTH_MODE=on`. Specs share these servers and
run one after the other, so a spec must clean up what it adds.

## Deploy and roll back

```mermaid
flowchart LR
    T["Tests pass"] --> P["Push to main"] --> G["PC: git pull --ff-only"] --> R["redeploy.bat"] --> H["Migrations run,<br/>health check"]
```

- Data stays in the `pgdata` volume. Before a deploy with a new migration, save the database:
  `docker compose exec -T db pg_dump -U traderz -Fc -f /tmp/traderz.dump traderz`, then
  `docker compose cp db:/tmp/traderz.dump .`
- Going back to an older version is safe only if no migration ran in between.
- Never commit `.env` or other secrets.
