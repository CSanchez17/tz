from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Traderz")


class TradingViewAlert(BaseModel):
    symbol: str
    timeframe: str
    secret: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/signals")
def signals() -> list[dict]:
    return []  # TODO Phase 3: read from Postgres


@app.post("/webhook/tradingview")
def tradingview(alert: TradingViewAlert) -> dict:
    # TODO: compare alert.secret with a WEBHOOK_SECRET setting, then run the pipeline for alert.symbol
    return {"received": alert.symbol}
