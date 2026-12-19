import numpy as np
import pandas as pd

from app.core.buy_plan import plan
from app.services import positions


def daily(closes):
    idx = pd.date_range("2025-01-01", periods=len(closes), freq="D", tz="UTC")
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1e6})


def test_uptrend_buys_first_third_now_and_stages_the_rest_lower():
    p = plan(daily(np.linspace(80, 120, 300)))
    t1, t2, t3 = p["tranches"]
    assert t1["status"] == "buy" and t1["price"] == p["close"]
    assert p["close"] > t2["price"] > t3["price"] > p["structural_stop"]
    assert not p["structure_broken"]
    # 1% risk / distance from the average entry to the stop
    assert round(p["max_position_pct"], 1) == round(min(100, 1 / p["stop_distance_pct"] * 100), 1)


def test_market_headwind_holds_the_first_tranche():
    p = plan(daily(np.linspace(80, 120, 300)), market_headwind=True)
    assert p["tranches"][0]["status"] == "wait" and "headwind" in p["summary"]


def test_deepest_tranche_has_room_above_the_stop():
    p = plan(daily(np.linspace(80, 120, 300)))
    assert p["tranches"][2]["low"] - p["structural_stop"] >= p["atr"]


def test_downtrend_waits_for_the_200_day_average():
    p = plan(daily(np.linspace(120, 80, 300)))
    assert p["tranches"][0]["status"] == "wait"
    assert p["tranches"][0]["price"] == p["sma200"]


def test_weekly_close_below_structure_is_broken():
    closes = np.concatenate([np.full(290, 100.0), np.linspace(100, 60, 12)])
    p = plan(daily(closes))
    assert p["structure_broken"] and "Structure broken" in p["summary"]
    assert p["max_position_pct"] is None


def test_short_history_has_no_plan():
    assert plan(daily(np.full(15, 100.0))) is None


def test_allocation_flags_drift_outside_band(monkeypatch):
    monkeypatch.setattr(positions, "to_base", lambda amount, currency: amount)
    rows = [{"symbol": "A", "value": 7000.0, "currency": "EUR"}, {"symbol": "B", "value": 3000.0, "currency": "EUR"}]
    a = positions.allocation(rows, {"A": 60, "B": 40, "C": 0.5})
    by = {r["symbol"]: r for r in a["rows"]}
    assert by["A"]["status"] == "over" and by["A"]["drift_pp"] == 10
    assert "sell about 1,000" in by["A"]["text"]
    assert by["B"]["status"] == "under"
    assert by["C"]["status"] == "ok" and by["C"]["weight_pct"] == 0


def test_new_listing_gets_a_two_half_plan_from_the_listing_range():
    c = np.concatenate([np.linspace(100, 80, 6), np.linspace(80, 130, 25)])
    p = plan(daily(c))
    assert p["young"] and p["sma200"] is None and len(p["tranches"]) == 2
    assert p["structural_stop"] < min(c) * 0.99  # below the low since listing
    assert p["tranches"][1]["price"] < p["close"]
