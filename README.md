# Traderz

Signal engine for US stocks, ETFs and crypto: deterministic technical playbook in Python, local LLM for news triage,
GPT-6.3 Astra for gated narrative audits, React dashboard and Telegram alerts.

- [ARCHITECTURE.md](ARCHITECTURE.md): stack, pipeline, playbook, roadmap, changes vs v2.0
- [MONETIZATION.md](MONETIZATION.md): business model, pricing, EU/Germany regulatory notes
- [backend/docs/playbook.md](backend/docs/playbook.md): trading rules

> Research and personal-use software. Not investment advice.

## Status

Phase 1 (data & math core). Implemented: indicators, risk engine, schemas, crypto OHLCV (ccxt), dev stock data (yfinance),
Telegram sender, FastAPI skeleton. TODO markers show the next steps.

## Run (Windows, PowerShell)

```powershell
docker compose up -d                 # PostgreSQL
cd backend
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env            # fill in keys
pytest -q
uvicorn app.main:app --reload        # http://localhost:8000/docs
```

Local LLM (OpenAI-compatible, e.g. vLLM in WSL2 or llama.cpp `llama-server`), then set `LOCAL_LLM_BASE_URL` in `.env`.

## Layout

```text
backend/app/core       indicators, playbook, risk engine (pure Python, tested)
backend/app/services   market data, news, SEC, Telegram
backend/app/agents     LLM client, triage, forensic auditor
backend/app/schemas    TradeSignal, NarrativeAudit
backend/app/db         SQLAlchemy models
frontend/              Phase 4 dashboard
```
