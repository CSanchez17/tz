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


def test_momentum_gives_one_signal_on_the_first_bar_of_the_new_month():
    closes = np.concatenate([np.linspace(100, 200, 400), np.linspace(200, 90, 200), np.linspace(90, 260, 300)])
    data = daily(closes)
    seen = []
    was = None
    for n in range(380, len(data) + 1):
        s = {x["id"]: x for x in current_states(data.iloc[:n])}["tsmom_12m"]
        changed = was is not None and s["in_position"] != was
        assert (s["action"] in ("BUY", "SELL")) == changed  # one signal per change, on the bar where the advice changes
        if changed:
            assert data.index[n - 1].day == 1
            seen.append(s["action"])
        was = s["in_position"]
    assert seen == ["SELL", "BUY"]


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


def test_scenarios_preview_the_next_close():
    from app.core.strategies import verdict

    v = verdict(current_states(daily(np.linspace(100, 200, 400))), 200.0)
    cases = {s["case"]: s for s in v["scenarios"]}
    assert cases["below"]["price"] == v["next_sell"]["price"] and cases["below"]["action_after"] == "WAIT"
    assert "stays HOLD" in (cases.get("between") or cases["otherwise"])["text"]
    v = verdict(current_states(daily(np.linspace(200, 100, 400))), 100.0)
    above = next(s for s in v["scenarios"] if s["case"] == "above")
    assert above["action_after"] == "WAIT" and "buy signal" in above["text"]


def test_events_mark_buys_and_sells_after_warm_up():
    from app.core.strategies import events

    closes = np.concatenate([np.linspace(100, 200, 300), np.linspace(200, 120, 150)])
    ev = events(daily(closes))
    assert ev and {e["side"] for e in ev} == {"BUY", "SELL"}
    assert [e["time"] for e in ev] == sorted(e["time"] for e in ev)
    trend = [e for e in ev if e["strategy"] == "trend_sma200"]
    assert trend[-1]["side"] == "SELL" and trend[-1]["rule"] == "Trend"


def test_backtest_reports_sharpe_and_out_of_sample():
    rng = np.random.default_rng(3)
    r = backtest(daily(100 * np.cumprod(1 + rng.normal(0.0004, 0.01, 1200))), "trend_sma200")
    assert r["sharpe"] is not None and r["buy_hold_sharpe"] is not None
    oos = r["out_of_sample"]
    assert oos is not None
    assert oos["period"][0] > r["period"][0] and oos["period"][1] == r["period"][1]
    for k in ("return_pct", "max_drawdown_pct", "sharpe", "buy_hold_return_pct", "buy_hold_max_drawdown_pct", "buy_hold_sharpe"):
        assert k in oos


def test_advice_by_holding_time():
    from app.core.strategies import by_holding_time

    def lines(closes, action, broad=True):
        return {r["period"]: r for r in by_holding_time(current_states(daily(closes)), action, broad)}

    up = list(np.linspace(100, 200, 400))
    calm = lines(up, "HOLD")
    assert [calm[p]["action"] for p in ("Days", "Months", "Long term")] == ["WAIT", "BUY / HOLD", "HOLD"]
    dip = up + [197.0, 194.0]
    assert lines(dip, "HOLD")["Days"]["action"] in ("BUY", "HOLD")
    assert lines(dip, "HOLD", broad=False)["Days"]["action"] == "N/A"
    assert lines(list(np.linspace(200, 100, 400)), "STAY OUT")["Months"]["action"] == "STAY OUT"


def test_advice_by_holding_time_without_history():
    from app.core.strategies import by_holding_time

    rows = by_holding_time(current_states(daily(np.linspace(80, 90, 25))), "N/A", True)
    assert [r["action"] for r in rows] == ["N/A"] * 3 and "200 days" in rows[0]["text"] and "253 days" in rows[1]["text"]
