import logging

import httpx

from app.config import settings

log = logging.getLogger(__name__)

EXPERIMENTAL = (
    "EXPERIMENTAL 1-hour setup: in a test on 88 stocks and funds (March 2024 to December 2026) these lost 0.37 of the "
    "amount risked per trade on average."
)
DISCLAIMER = "Automated research signal, not investment advice."


def format_ticket(record: dict) -> str:
    s, r = record["signal"], record["risk"]
    lo, hi = s["entry_zone"]
    return (
        f"EXPERIMENTAL · {s['action']} {s['symbol']} ({s['timeframe']})\n"
        f"Entry {lo:.2f}-{hi:.2f} | SL {s['stop_loss']:.2f} | TP1 {s['take_profit_1']:.2f} | TP2 {s['take_profit_2']:.2f}\n"
        f"R:R {r['reward_risk']} | size {r['quantity']} | risk ${r['dollar_risk']}\n"
        f"{s['when_to_act']}\n\n{EXPERIMENTAL}\n{DISCLAIMER}"
    )


def send(text: str) -> None:
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return
    try:
        httpx.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": settings.telegram_chat_id, "text": text},
            timeout=10,
        ).raise_for_status()
    except httpx.HTTPError as e:
        log.warning("telegram send failed: %s", e)
