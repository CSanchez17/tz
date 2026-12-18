import numpy as np
import pandas as pd

from app.core.strategies import STRATEGIES, backtest, current_states


def daily(closes):
    idx = pd.date_range("2022-01-01", periods=len(closes), freq="D", tz="UTC")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6})


def test_uptrend_is_long_for_trend_rules():
    states = {s["id"]: s for s in current_states(daily(np.linspace(100, 200, 400)))}
    assert states["trend_sma200"]["in_position"]
    assert states["tsmom_12m"]["in_position"]
    assert states["trend_sma200"]["exit_level"] < 200


def test_trend_filter_sells_on_cross_below_sma200():
    closes = list(np.linspace(100, 200, 400)) + [150.0]  # collapse through the 200-day SMA (~150.1)
    s = {x["id"]: x for x in current_states(daily(closes))}["trend_sma200"]
    assert s["action"] == "SELL" and not s["in_position"]


def test_backtest_flat_strategy_has_no_trades_and_costs_nothing():
    res = backtest(daily(np.linspace(200, 100, 400)), "trend_sma200")  # downtrend: never above SMA200
    assert res["trades"] == 0 and res["return_pct"] == 0.0 and res["exposure_pct"] == 0.0


def test_backtest_reports_every_strategy():
    data = daily(100 + 10 * np.sin(np.arange(800) / 15) + np.arange(800) * 0.05)
    for s in STRATEGIES:
        r = backtest(data, s.id)
        assert r["max_drawdown_pct"] <= 0 and 0 <= r["exposure_pct"] <= 100


def test_position_held_since_warmup_has_unknown_entry():
    states = {s["id"]: s for s in current_states(daily(np.linspace(100, 200, 400)))}
    tsmom = states["tsmom_12m"]  # long from the first decidable month end: the real entry predates the data
    assert tsmom["entry_ts"] is None and tsmom["entry_price"] is None
    assert "start of the loaded history" in tsmom["guidance"]
    assert backtest(daily(np.linspace(100, 200, 400)), "tsmom_12m")["open_trade"]


def test_short_history_waits_and_refuses_backtest():
    import pytest

    from app.core.strategies import InsufficientHistory

    states = current_states(daily(np.linspace(80, 90, 25)))  # a recent IPO: a month of bars
    assert all(s["action"] == "WAIT" and not s["ready"] for s in states)
    assert "Not enough history" in states[0]["guidance"]
    with pytest.raises(InsufficientHistory):
        backtest(daily(np.linspace(80, 90, 25)), "trend_sma200")


def test_verdict_summarises_rules_and_next_prices():
    from app.core.strategies import verdict

    data = daily(np.linspace(100, 200, 400))
    v = verdict(current_states(data), 200.0)
    assert v["action"] == "HOLD" and v["headline"].startswith("Mixed: 2 of 4") and v["next_sell"]["price"] < 200
    down = daily(np.linspace(200, 100, 400))
    v = verdict(current_states(down), 100.0)
    assert v["action"] == "STAY OUT" and v["next_buy"]["price"] > 100
    assert verdict(current_states(daily(np.linspace(80, 90, 25))), 90.0)["action"] == "N/A"
