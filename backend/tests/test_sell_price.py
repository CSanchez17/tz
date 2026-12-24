"""The sell price is checked against the rules themselves: just below it the move is sell, just above it is not."""

import numpy as np
import pandas as pd
import pytest

from app.core import holding, sell_price, young_listing
from app.core.strategies import current_states, verdict
from app.services import holding as service
from app.services.market_hours import coming_month_ends


def bars(closes, end="2026-12-23"):
    c = pd.Series(np.asarray(closes, float), index=pd.date_range(end=end, periods=len(closes), freq="B", tz="UTC"))
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6})


def extend(b, closes):
    c = pd.Series(np.asarray(closes, float), index=pd.date_range(b.index[-1] + pd.offsets.BDay(), periods=len(closes), freq="B", tz="UTC"))
    return pd.concat([b, pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6})])


def prices(b, symbol="AAPL"):
    states = current_states(b)
    return service.sell_prices(symbol, "STOCK", b, states, verdict(states, float(b["close"].iloc[-1])), service.rules(symbol, "STOCK", b))


def walk(seed, drift):
    return bars(100 * np.cumprod(1 + np.random.default_rng(seed).normal(drift, 0.012, 420)))


def test_month_and_year_levels_agree_with_the_rules():
    checked = {"monthly": 0, "long": 0}
    for seed in range(40):
        b = walk(seed, 0.0006 if seed % 2 else 0.0)
        ends = dict(coming_month_ends("AAPL", "STOCK", b.index[-1]))
        for period, sold in (("monthly", "STAY OUT"), ("long", "KEEP HALF")):
            level = prices(b)[period]
            if level is None or level["price"] is None:
                continue
            days = ends[level["from"]]
            for factor, expected in ((0.999, True), (1.001, False)):
                later = extend(b, [*[b["close"].iloc[-1]] * (days - 1), level["price"] * factor])
                now = holding.state(later, "STOCK", False, True)[period]["action"]
                assert (now == sold) is expected, (seed, period, factor)
            checked[period] += 1
    assert min(checked.values()) >= 5  # the walks cover both


def test_daily_level_switches_the_last_light_off():
    checked = 0
    for seed in range(60):
        b = walk(seed, 0.0002)
        states = current_states(b)
        on = {s["id"] for s in states if s["in_position"]}
        level = prices(b)["daily"]
        if not on:
            assert level["now"]
        elif on <= {"trend_sma200", "donchian_55_20"}:
            after = current_states(extend(b, [level["price"] * 0.99]))
            assert not any(s["in_position"] for s in after if s["id"] in on) and level["from"] is None
            checked += 1
        elif "rsi2_meanrev" in on:
            assert level["price"] is None and "pullback" in level["text"]
        else:
            assert level["from"] == "2027-01-04"  # after the month end and the holiday
    assert checked >= 3


@pytest.mark.parametrize("symbol", ["AAPL", "SPY"])
def test_reasons_where_there_is_no_price(symbol):
    rising = bars(np.linspace(100, 200, 420))
    p = prices(rising, symbol)
    assert p["monthly"]["price"] is None and "whatever the price does" in p["monthly"]["text"]
    assert (p["long"]["price"] is None) is (symbol == "SPY")
    falling = prices(bars(np.linspace(200, 100, 420)), symbol)
    assert falling["daily"]["now"] and falling["monthly"]["now"] and falling["long"]["now"] is (symbol == "AAPL")


def test_a_new_listing_is_sold_below_its_first_day_low():
    b = bars(np.linspace(100, 110, 60))
    level = service.sell_prices("AAPL", "STOCK", b, current_states(b), young_listing.analyze(b)["verdict"], service.rules("AAPL", "STOCK", b))
    assert level["monthly"] is None and level["long"] is None and level["daily"]["price"] == 100
    for close, sold in ((99.9, True), (100.1, False)):
        assert (young_listing.analyze(extend(b, [close]))["verdict"]["action"] == "STAY OUT") is sold


def test_a_crypto_year_has_365_days():
    ends = coming_month_ends("BTC/USD", "CRYPTO", pd.Timestamp("2026-12-24", tz="UTC"))
    assert ends[:2] == [("2026-12-31", 7), ("2027-01-31", 38)]
    assert sell_price._month_end_level(pd.Series([100.0] * 365), 365, 7) == pytest.approx(100)
