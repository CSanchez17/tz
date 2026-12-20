"""Alpaca paper trading. Only for your own account; never route orders for other people (see docs/MONETIZATION.md)."""

import httpx

from app.config import settings

PAPER_URL = "https://paper-api.alpaca.markets/v2/orders"


class BrokerError(Exception):
    pass


def submit_bracket_order(signal: dict, quantity: float) -> dict:
    if not (settings.alpaca_api_key and settings.alpaca_secret_key):
        raise BrokerError("Alpaca keys are not configured")
    if signal["asset_class"] in ("CRYPTO", "INDEX"):
        raise BrokerError("Paper orders are only wired for stocks and ETFs")
    if any(c in signal["symbol"] for c in ".^"):
        raise BrokerError("Alpaca only trades US-listed symbols")
    if quantity < 1:
        raise BrokerError("Quantity is below one share")
    entry = round(sum(signal["entry_zone"]) / 2, 2)
    order = {
        "symbol": signal["symbol"],
        "qty": str(int(quantity)),
        "side": "buy" if signal["action"] == "LONG" else "sell",
        "type": "limit",
        "limit_price": str(entry),
        "time_in_force": "day",
        "order_class": "bracket",
        "take_profit": {"limit_price": str(round(signal["take_profit_1"], 2))},
        "stop_loss": {"stop_price": str(round(signal["stop_loss"], 2))},
    }
    headers = {"APCA-API-KEY-ID": settings.alpaca_api_key, "APCA-API-SECRET-KEY": settings.alpaca_secret_key}
    r = httpx.post(PAPER_URL, json=order, headers=headers, timeout=20)
    if r.status_code >= 400:
        raise BrokerError(f"Alpaca rejected the order: {r.text}")
    return r.json()
