"""Narrative audit on the cloud model (GPT-6.3 Astra), gated by triggers and a monthly budget."""

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import llm_client
from app.agents.prompts import FORENSIC_SYSTEM
from app.config import settings
from app.db.models import LlmUsage
from app.schemas.narrative_audit import NarrativeAudit
from app.services import sec_collector

log = logging.getLogger(__name__)

# USD per 1M tokens, verified 2026-12-17. Above 272k input tokens the whole request is billed at LONG_CTX rates.
PRICE = {"input": 8.0, "cached": 0.40, "output": 40.0}
PRICE_LONG_CTX = {"input": 16.0, "cached": 0.80, "output": 60.0}
LONG_CTX_THRESHOLD = 272_000


def estimate_cost(input_tokens: int, output_tokens: int, cached_tokens: int = 0, batch: bool = False) -> float:
    p = PRICE_LONG_CTX if input_tokens > LONG_CTX_THRESHOLD else PRICE
    fresh = input_tokens - cached_tokens
    cost = (fresh * p["input"] + cached_tokens * p["cached"] + output_tokens * p["output"]) / 1_000_000
    return cost / 2 if batch else cost


def spent_this_month(db: Session) -> float:
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return float(db.scalar(select(func.coalesce(func.sum(LlmUsage.cost_usd), 0.0)).where(LlmUsage.created_at >= start)))


def should_audit(recent_filing: bool, earnings_near: bool, rvol: float, divergence: bool, db: Session) -> bool:
    if not settings.openai_api_key or settings.data_mode == "demo":
        return False
    if not (recent_filing or earnings_near or rvol >= settings.audit_rvol or divergence):
        return False
    if spent_this_month(db) >= settings.monthly_cloud_budget_usd:
        log.info("cloud budget reached, skipping audit")
        return False
    return True


def audit(symbol: str, market: dict, news: list[dict], filings: list[dict], db: Session) -> NarrativeAudit | None:
    evidence = {"symbol": symbol, "market": market, "news": news, "filings": filings}
    main = next((f for f in filings if f["form"] in {"8-K", "10-Q", "10-K"}), None)
    if main:
        evidence["filing_text"] = {"url": main["url"], "text": sec_collector.filing_text(main["url"], settings.filing_max_chars)}
    try:
        response = llm_client.cloud().responses.parse(
            model=settings.cloud_llm_model,
            instructions=FORENSIC_SYSTEM,
            input=json.dumps(evidence),
            text_format=NarrativeAudit,
            max_output_tokens=6_000,
        )
    except Exception as e:
        log.warning("forensic audit failed for %s: %s", symbol, e)
        return None
    usage = response.usage
    cached = getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0) or 0
    db.add(LlmUsage(model=settings.cloud_llm_model, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                    cost_usd=estimate_cost(usage.input_tokens, usage.output_tokens, cached)))
    db.commit()
    return response.output_parsed
