"""GPT-6.3 Astra narrative audit, gated by triggers and a monthly budget. Calls are TODO Phase 4."""

from app.config import settings

# USD per 1M tokens, verified 2026-12-17 (developers.openai.com). Above 272k input the whole request uses LONG_CTX.
PRICE = {"input": 8.0, "cached": 0.40, "output": 40.0}
PRICE_LONG_CTX = {"input": 16.0, "cached": 0.80, "output": 60.0}
LONG_CTX_THRESHOLD = 272_000


def estimate_cost(input_tokens: int, output_tokens: int, batch: bool = False) -> float:
    p = PRICE_LONG_CTX if input_tokens > LONG_CTX_THRESHOLD else PRICE
    cost = (input_tokens * p["input"] + output_tokens * p["output"]) / 1_000_000
    return cost / 2 if batch else cost


def should_audit(has_recent_filing_or_earnings: bool, rvol: float, divergence: bool, spent_this_month: float) -> bool:
    if spent_this_month >= settings.monthly_cloud_budget_usd:
        return False
    return has_recent_filing_or_earnings or rvol >= settings.audit_rvol or divergence
