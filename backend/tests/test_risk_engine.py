from datetime import datetime, timezone

import pytest

from app.core.risk_engine import evaluate
from app.schemas.narrative_audit import NarrativeAudit
from app.schemas.trade_signal import TradeSignal


def make(**kw):
    base = dict(
        symbol="AAPL", asset_class="STOCK", timeframe="1h", bar_ts=datetime(2026, 12, 1, tzinfo=timezone.utc),
        action="LONG", when_to_act="on 1h close", entry_zone=(99.0, 101.0), stop_loss=98.0,
        take_profit_1=106.0, take_profit_2=110.0, confidence=6, theoretical_basis="pullback to EMA20",
        three_reasons_to_fail=["a", "b", "c"],
    )
    base.update(kw)
    return TradeSignal(**base)


def test_approved_and_sized():
    d = evaluate(make(), atr14=2.0, equity=10_000)
    assert d.approved, d.reasons
    assert d.reward_risk == 3.0
    assert d.quantity == 50  # 100 risk / 2 per share
    assert d.dollar_risk == 100


def test_rr_too_low():
    d = evaluate(make(take_profit_1=104.0), atr14=2.0, equity=10_000)
    assert not d.approved and any("R:R" in r for r in d.reasons)


def test_stop_too_tight():
    d = evaluate(make(), atr14=5.0, equity=10_000)
    assert not d.approved and any("ATR" in r for r in d.reasons)


def test_narrative_veto():
    audit = NarrativeAudit(
        symbol="AAPL", net_sentiment=0.8, manipulation_risk=8, price_narrative_divergence="ALIGNED",
        red_flags=[], integrity_verdict="CAUTION", forensic_summary="x",
    )
    d = evaluate(make(), atr14=2.0, audit=audit, equity=10_000)
    assert not d.approved and any("veto" in r for r in d.reasons)


def test_invalid_levels_rejected():
    with pytest.raises(ValueError):
        make(stop_loss=102.0)


def test_crypto_short_rejected():
    with pytest.raises(ValueError):
        make(asset_class="CRYPTO", action="SHORT", stop_loss=103.0, take_profit_1=94.0, take_profit_2=90.0)


def test_crypto_fractional():
    d = evaluate(make(asset_class="CRYPTO", symbol="BTC/USDT"), atr14=2.0, equity=1_000)
    assert d.quantity == 5.0
