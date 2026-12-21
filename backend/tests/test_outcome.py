import pandas as pd

from app.core.outcome import simulate
from app.schemas.trade_signal import TradeSignal

# Entry 100, stop 90 (1 R = 10), TP1 125 (2.5 R), TP2 150 (5 R)
LONG = TradeSignal(symbol="T", asset_class="STOCK", timeframe="1h", bar_ts="2026-01-01T00:00:00Z", action="LONG",
                   when_to_act="next bar", entry_zone=(99.5, 100.5), stop_loss=90, take_profit_1=125,
                   take_profit_2=150, confidence=5, theoretical_basis="test", three_reasons_to_fail=["a", "b", "c"])


def bars(*hl: tuple[float, float]) -> pd.DataFrame:
    idx = pd.date_range("2026-01-01T01:00:00Z", periods=len(hl), freq="h")
    return pd.DataFrame({"high": [h for h, _ in hl], "low": [l for _, l in hl]}, index=idx)


def test_stop_before_tp1_loses_one_r():
    assert (r := simulate(LONG, bars((101, 99), (100, 89)), 5)).outcome == "SL" and r.r == -1.0


def test_half_at_tp1_then_back_to_entry():
    r = simulate(LONG, bars((101, 99), (126, 110), (120, 99.9)), 5)
    assert r.outcome == "TP1" and r.r == 1.25  # half of 2.5 R, the other half at 0


def test_both_targets():
    r = simulate(LONG, bars((101, 99), (126, 110), (151, 130)), 5)
    assert r.outcome == "TP2" and r.r == 3.75  # (2.5 + 5) / 2


def test_still_running_after_tp1_stays_open():
    assert simulate(LONG, bars((101, 99), (126, 110), (130, 120)), 5).outcome == "OPEN"
