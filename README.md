# Traderz

Signal engine for US stocks, ETFs and crypto. A deterministic playbook in Python finds setups, a local LLM triages
news (optional), a cloud model (Anthropic Opus 5.5 by default, GPT-6.3 Astra optional) audits narratives on
high-signal events, and a React dashboard plus Telegram deliver the tickets.

> Research software. Not investment advice.

## Contents

- [How it works](#how-it-works)
- [Documentation](#documentation)
- [Quick start (demo data, no keys)](#quick-start-demo-data-no-keys)
- [Docker](#docker)
- [Live setup](#live-setup)
- [AI assistants (MCP)](#ai-assistants-mcp)
- [Public website](#public-website)
- [Backtest](#backtest)
- [Tests](#tests)
- [Repository layout](#repository-layout)

## How it works

```mermaid
flowchart LR
    D["Market data<br/>stocks · ETFs · crypto"] --> E["Python engine<br/>indicators, playbook,<br/>daily strategies, risk"]
    N["News and filings"] -. optional .-> L["Text triage +<br/>narrative audit"] -.-> E
    E --> DB[("PostgreSQL")]
    DB --> UI["Dashboard<br/>http://localhost:8500"]
    DB --> A["Alerts<br/>browser · Telegram"]
```

Every number and every trade decision is computed in Python; language models only read text and return a logged,
typed opinion. Details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Documentation

| Document | Contents |
| :--- | :--- |
| [docs/FEATURES.md](docs/FEATURES.md) | Every feature, what it shows and where its code is |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Stack, pipeline, playbook, dashboard, database, implementation status |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phases, what is done, in progress and next |
| [docs/PLAYBOOK.md](docs/PLAYBOOK.md) | Trading rules in plain words |
| [docs/MONETIZATION.md](docs/MONETIZATION.md) | Business model, pricing, EU/Germany regulatory notes |
| [docs/USER_MANAGEMENT.md](docs/USER_MANAGEMENT.md) | Plan: accounts, plans and limits, Stripe payments, GDPR |

## Quick start (demo data, no keys)

```powershell
# Backend
cd backend
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATA_MODE="demo"; $env:DATABASE_URL="sqlite:///traderz.db"
uvicorn app.main:app --reload --port 8500   # http://localhost:8500/docs

# Frontend (second terminal)
cd frontend
npm install
npm run dev                              # http://localhost:8501, proxies /api to :8500
```

## Docker

```powershell
copy .env.example backend\.env          # optional; without it the app starts with defaults
redeploy.bat                             # build + (re)start PostgreSQL and app on http://localhost:8500
docker compose logs -f app
```

```mermaid
flowchart LR
    R["redeploy.bat"] --> B["docker compose up -d --build --wait"]
    B --> W["web stage: npm ci + vite build"]
    B --> P["python stage: FastAPI + built dashboard"]
    P --> APP["app :8500<br/>migrates DB on start"]
    B --> PG[("db: PostgreSQL 17<br/>127.0.0.1:8502, volume pgdata")]
    APP --> PG
```

- One image: the dashboard is built in a Node stage and served by FastAPI; the app runs as a non-root user with a health check.
- `DATABASE_URL` is set by compose to the `db` service; app settings come from `backend/.env`.
- Ports (range 8500-8599 reserved for this stack): app 8500, PostgreSQL 8502 (localhost only), Vite dev server 8501,
  Playwright test server 8503. Override with `APP_PORT` / `DB_PORT`. `DB_BIND=0.0.0.0` in `.env` next to `docker-compose.yml` opens the database port to other devices.
- Database password: `powershell -ExecutionPolicy Bypass -File set-db-password.ps1` sets a new random one, saves it as
  `DB_PASSWORD` in `.env` next to `docker-compose.yml` and in `credentials.txt` (both ignored by git), and redeploys.
  Without it the password is `traderz`.
- `redeploy.bat` rebuilds the image, recreates changed containers, waits until they are healthy and prunes old images.
  Data in the `pgdata` volume is kept.
- Docker runs as Docker Engine inside WSL (Ubuntu), no Docker Desktop. `redeploy.bat` uses `docker.exe` if it is on
  PATH, otherwise `wsl.exe -e docker`; in a WSL shell use `./redeploy.sh`. `open-vscode-wsl.cmd` opens the repo in
  VS Code connected to WSL (needs the WSL extension).
- On start the app upgrades the database schema to the latest version (Alembic migrations in `backend/app/db/migrations`).
- A local LLM on the host is reachable as `LOCAL_LLM_BASE_URL=http://host.docker.internal:<port>/v1`.
- Demo data in Docker: set `DATA_MODE=demo` in `backend/.env`.

## Live setup

1. `docker compose up -d db` (PostgreSQL only; or run everything with Docker, see above).
2. `copy .env.example backend\.env` and fill in the keys you have. Everything is optional except market data:
   without Alpaca keys stocks fall back to yfinance (development only).
3. Narrative audit: runs simulated by default (rule-based, no key, no cost). For a real audit set
   `AUDIT_PROVIDER=anthropic` + `ANTHROPIC_API_KEY`, or `AUDIT_PROVIDER=openai` + `OPENAI_API_KEY`.
   Spend is capped by `MONTHLY_CLOUD_BUDGET_USD`.
4. Local LLM (optional, off by default): any OpenAI-compatible server, e.g. `vllm serve Qwen/Qwen3.8-27B` (WSL2) or llama.cpp `llama-server`,
   then `LOCAL_LLM_ENABLED=true`.
5. Telegram (optional): `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `backend/.env`.
6. `cd frontend && npm run build`. The backend serves `frontend/dist` at http://localhost:8500.
7. `cd backend && uvicorn app.main:app --port 8500`. With `SCHEDULER_ENABLED=true` it scans at :02/:17/:32/:47,
   stocks only during NYSE hours, crypto 24/7.

TradingView alerts: POST `{"symbol": "AAPL", "secret": "<WEBHOOK_SECRET>"}` to `/api/webhook/tradingview`.

## AI assistants (MCP)

The running app is an MCP server at `http://localhost:8500/mcp` (Streamable HTTP), so an AI assistant can read the
watchlist advice, one asset, news, hourly setups, market state, events, the portfolio and the track record.

- Read-only: no tool changes data or places orders.
- Only with `AUTH_MODE=off`. Clients must run on this computer or use the address in `PUBLIC_URL`; other host names and
  websites are refused.
- What a tool returns, the portfolio included, goes to the AI service behind the client.

## Public website

Crawlers are asked to stay away (`robots.txt`, `noindex`) until `SEARCH_INDEXING=true`. Then `robots.txt` and
`sitemap.xml` offer the start page and `/track-record`, which is also sent as plain HTML for crawlers without JavaScript.
Set `PUBLIC_URL` to the https address first, and see [MONETIZATION](docs/MONETIZATION.md) for the legal steps before that.

## Backtest

```powershell
cd backend
python -m app.backtest SPY --asset-class ETF --bars 3000 [--show-trades]
python -m app.backtest SPY --asset-class ETF --strategies [--days 1500]
```

Walk-forward over 1h bars with daily context from the previous day only. Reports win rate, profit factor,
expectancy and max drawdown in R, plus buy-and-hold for comparison. Fees and slippage: `FEE_BPS`, `SLIPPAGE_BPS`.
`--strategies` backtests the four daily technical-analysis strategies (same code as the live alerts) on daily bars.

## Tests

With only Docker installed (no Node or Python on the PC), run everything in a container:

```powershell
test.bat                                 # Windows; ./test.sh in WSL. Runs pytest + Playwright, the running app is not touched
```

Without Docker:

```powershell
cd frontend
npx playwright install chromium          # once
npm run test:e2e                         # builds the UI, starts the backend in demo mode, runs UI + API tests
cd ..\backend; pytest -q                 # core math and API checks
```

Playwright starts the backend with `backend/.venv` (override with `PYTHON=...`), a fresh SQLite file in the temp folder and a pinned
demo clock, so runs are deterministic and need no keys. Report: `frontend/playwright-report/`.

## Repository layout

```text
docs/                    features, architecture, roadmap, playbook, monetization
backend/app/core         pure math: indicators, playbook, risk engine, strategies, buy/exit plans, chart reading
backend/app/services     market data, quotes, FX, market hours, events, news, SEC, alerts, Telegram, broker
backend/app/agents       LLM clients, news triage, forensic auditor
backend/app/schemas      Pydantic contracts
backend/app/db           models, session, Alembic migrations
backend/app/pipeline.py  scan one symbol end to end
backend/app/scanner.py   watchlist scans, alerts, scheduler
backend/app/backtest.py  walk-forward backtest CLI
backend/tests            pytest
frontend/src             React dashboard (Lightweight Charts); chart/ holds the drawing tools
frontend/e2e             Playwright UI and API tests
```

Full tree: [docs/ARCHITECTURE.md §4](docs/ARCHITECTURE.md#4-repository-structure).
