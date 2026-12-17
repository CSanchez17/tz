"""Deterministic risk checks and position sizing. LLMs never touch these numbers."""

import math
from typing import Literal

from pydantic import BaseModel

from app.config import settings
from app.schemas.narrative_audit import NarrativeAudit
from app.schemas.trade_signal import TradeSignal


class RiskDecision(BaseModel):
    approved: bool
    reasons: list[str]
    entry: float
    risk_per_unit: float
    reward_risk: float
    quantity: float
    dollar_risk: float


def evaluate(
    signal: TradeSignal,
    atr14: float,
    audit: NarrativeAudit | None = None,
    equity: float | None = None,
    sizing: Literal["whole", "fractional"] | None = None,
) -> RiskDecision:
    equity = settings.account_equity if equity is None else equity
    if sizing is None:
        sizing = "fractional" if signal.asset_class == "CRYPTO" else "whole"

    entry = sum(signal.entry_zone) / 2
    risk_per_unit = abs(entry - signal.stop_loss)
    reward = abs(signal.take_profit_1 - entry)
    rr = reward / risk_per_unit if risk_per_unit else 0.0
    reasons: list[str] = []

    if signal.action == "NO_TRADE":
        reasons.append("no trade")
    if risk_per_unit < settings.min_stop_atr * atr14:
        reasons.append(f"stop closer than {settings.min_stop_atr} x ATR")
    if rr < settings.min_rr:
        reasons.append(f"R:R {rr:.2f} < {settings.min_rr}")
    if audit and signal.action == "LONG":
        if audit.manipulation_risk >= settings.veto_manipulation_risk:
            reasons.append(f"narrative veto: manipulation_risk {audit.manipulation_risk}")
        if audit.price_narrative_divergence == "EUPHORIA_NO_VOLUME":
            reasons.append("narrative veto: euphoria without volume")
        if audit.integrity_verdict == "VETO_NARRATIVE_RISK":
            reasons.append("narrative veto: integrity verdict")

    qty = (equity * settings.max_risk_pct) / risk_per_unit if risk_per_unit else 0.0
    qty = math.floor(qty) if sizing == "whole" else round(qty, 6)
    if qty <= 0:
        reasons.append("position size is zero")

    return RiskDecision(
        approved=not reasons,
        reasons=reasons,
        entry=entry,
        risk_per_unit=risk_per_unit,
        reward_risk=round(rr, 2),
        quantity=qty,
        dollar_risk=round(qty * risk_per_unit, 2),
    )
