"""Narrative audit on a cloud model, gated by triggers and a monthly budget.

Provider is configurable (AUDIT_PROVIDER): "simulated" (default, no API call), "anthropic" (Opus 5.5) or
"openai" (GPT-6.3 Astra).
"""

import json
import logging
import math
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens. long_ctx_* apply to the whole request above long_ctx_threshold input tokens."""

    input: float
    cached: float
    output: float
    long_ctx_threshold: int | None = None
    long_ctx_input: float = 0.0
    long_ctx_cached: float = 0.0
    long_ctx_output: float = 0.0


# Verified 2026-12-17 against the providers' model pages.
PRICES = {
    "claude-opus-5-5": Price(input=4.0, cached=0.20, output=20.0),
    "gpt-6.3-astra": Price(8.0, 0.40, 40.0, 272_000, 16.0, 0.80, 60.0),
}
FALLBACK_PRICE = PRICES["claude-opus-5-5"]


def estimate_cost(model: str, input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> float:
    """`input_tokens` excludes cache reads; `cached_tokens` are billed at the cache-read rate."""
    p = PRICES.get(model, FALLBACK_PRICE)
    total_in = input_tokens + cached_tokens
    if p.long_ctx_threshold and total_in > p.long_ctx_threshold:
        rates = (p.long_ctx_input, p.long_ctx_cached, p.long_ctx_output)
    else:
        rates = (p.input, p.cached, p.output)
    return (input_tokens * rates[0] + cached_tokens * rates[1] + output_tokens * rates[2]) / 1_000_000


def configured() -> bool:
    if settings.audit_provider == "simulated":
        return True
    if settings.data_mode == "demo":
        return False
    return bool(settings.anthropic_api_key if settings.audit_provider == "anthropic" else settings.openai_api_key)


def spent_this_month(db: Session) -> float:
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return float(db.scalar(select(func.coalesce(func.sum(LlmUsage.cost_usd), 0.0)).where(LlmUsage.created_at >= start)))


def should_audit(recent_filing: bool, earnings_near: bool, rvol: float, divergence: bool, db: Session) -> bool:
    if not configured():
        return False
    if not (recent_filing or earnings_near or rvol >= settings.audit_rvol or divergence):
        return False
    if spent_this_month(db) >= settings.monthly_cloud_budget_usd:
        log.info("cloud budget reached, skipping audit")
        return False
    return True


def audit(symbol: str, market: dict, news: list[dict], filings: list[dict], db: Session) -> NarrativeAudit | None:
    if settings.audit_provider == "simulated":
        return simulate(symbol, market)
    evidence = {"symbol": symbol, "market": market, "news": news, "filings": filings}
    main = next((f for f in filings if f["form"] in {"8-K", "10-Q", "10-K"}), None)
    if main:
        evidence["filing_text"] = {"url": main["url"], "text": sec_collector.filing_text(main["url"], settings.filing_max_chars)}
    run = _audit_anthropic if settings.audit_provider == "anthropic" else _audit_openai
    try:
        result, model, fresh_in, cached_in, out = run(json.dumps(evidence))
    except Exception as e:  # a failed audit must never stop the pipeline
        log.warning("forensic audit failed for %s: %s", symbol, e)
        return None
    db.add(LlmUsage(model=model, input_tokens=fresh_in + cached_in, output_tokens=out,
                    cost_usd=estimate_cost(model, fresh_in, out, cached_in)))
    db.commit()
    return result


def _audit_anthropic(evidence: str) -> tuple[NarrativeAudit | None, str, int, int, int]:
    response = llm_client.anthropic_cloud().beta.messages.parse(
        model=settings.anthropic_model,
        max_tokens=16_000,
        system=[{"type": "text", "text": FORENSIC_SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": evidence}],
        output_format=NarrativeAudit,
        output_config={"effort": settings.anthropic_effort},
        # On a safety decline the API retries on a suitable fallback model inside the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    u = response.usage
    cached = (u.cache_read_input_tokens or 0)
    fresh = u.input_tokens + (u.cache_creation_input_tokens or 0)
    if response.stop_reason == "refusal":
        category = response.stop_details.category if response.stop_details else None
        log.warning("audit refused (category=%s)", category)
        return None, response.model, fresh, cached, u.output_tokens
    if response.stop_reason == "max_tokens":
        log.warning("audit hit max_tokens, discarding partial output")
        return None, response.model, fresh, cached, u.output_tokens
    return response.parsed_output, response.model, fresh, cached, u.output_tokens


def _audit_openai(evidence: str) -> tuple[NarrativeAudit | None, str, int, int, int]:
    response = llm_client.openai_cloud().responses.parse(
        model=settings.openai_model,
        instructions=FORENSIC_SYSTEM,
        input=evidence,
        text_format=NarrativeAudit,
        max_output_tokens=6_000,
    )
    u = response.usage
    cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
    return response.output_parsed, settings.openai_model, u.input_tokens - cached, cached, u.output_tokens


def simulate(symbol: str, market: dict) -> NarrativeAudit:
    """Deterministic stand-in for the cloud audit, derived from price and volume only. No API call, no cost."""
    move_atr = market["move_5_bars"] / market["atr14"] if market["atr14"] else 0.0
    rvol = market["rvol"]
    if move_atr > 2 and rvol < 1:
        divergence = "EUPHORIA_NO_VOLUME"
    elif move_atr < -2 and rvol >= 2:
        divergence = "PANIC_AT_SUPPORT"
    elif move_atr > 3 and rvol >= 4:
        divergence = "SELL_THE_NEWS"
    else:
        divergence = "ALIGNED"
    risk = 2 + (divergence != "ALIGNED") * 3 + (divergence == "EUPHORIA_NO_VOLUME") * 3
    verdict = "VETO_NARRATIVE_RISK" if risk >= settings.veto_manipulation_risk else ("CAUTION" if risk >= 5 else "RELIABLE")
    return NarrativeAudit(
        symbol=symbol,
        net_sentiment=round(math.tanh(move_atr / 3), 2),
        manipulation_risk=min(risk, 10),
        price_narrative_divergence=divergence,
        red_flags=[],
        integrity_verdict=verdict,
        forensic_summary=(
            f"SIMULATED audit (no model called): 5-bar move {move_atr:+.2f} ATR at RVOL {rvol:.2f}. "
            "Set AUDIT_PROVIDER=anthropic and ANTHROPIC_API_KEY for a real narrative audit."
        ),
    )
