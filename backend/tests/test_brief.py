from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from app.core.brief import brief, month_part, next_event, week_part
from app.core.strategies import _classify, _scenarios
from app.services import events

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 15, 30, tzinfo=timezone.utc)


def state(longs: int, stale: bool = False, today: list[str] | None = None) -> dict:
    action, headline, detail = _classify(longs, 4)
    buy = {"price": 110.0, "change": "+10.0%", "rule": "Trend"} if longs < 4 else None
    sell = {"price": 95.0, "change": "-5.0%", "rule": "Breakout"} if longs == 4 else None
    return {
        "verdict": {"action": action, "headline": headline, "detail": detail, "today": today or [], "next_buy": buy,
                    "next_sell": sell, "scenarios": _scenarios(action, longs, 4, buy, sell)},
        "stale": stale, "bar_ts": "2026-12-11T00:00:00+00:00", "long_count": longs, "ready_count": 4,
    }


def say(s: dict, **kw) -> str:
    return " ".join(brief("Apple", "STOCK", "USD", s, TODAY, **kw)["sentences"])


@pytest.mark.parametrize("longs,expected", [
    (4, "Apple: buy or hold. 4 of 4 rules are positive. The trend is up: holding, or buying with a stop, fits the rules. "
        "A daily close below 95.00, 5.0 percent lower, would be a sell signal, but the verdict would stay buy or hold."),
    (2, "Apple: hold. 2 of 4 rules are positive. Keep what you own, no new buy. "
        "A daily close above 110.00, 10.0 percent higher, would change it to buy or hold."),
    (1, "Apple: wait. 1 of 4 rules is positive. Don't buy more, keep what you own. "
        "A daily close above 110.00, 10.0 percent higher, would change it to hold, not yet to buy."),
    (0, "Apple: stay out. 0 of 4 rules are positive. Don't buy until the rules turn. "
        "A daily close above 110.00, 10.0 percent higher, would change it to wait, not yet to buy."),
])
def test_wording_of_each_verdict(longs, expected):
    assert say(state(longs)) == expected


def test_saved_prices_give_no_action():
    text = say(state(4, stale=True), pnl_pct=5.0)
    assert text == ("Apple: the prices are saved ones from Friday, not current. The verdict then was buy or hold. "
                    "Don't buy or sell on it until the connection is back.")


def test_position_signals_and_sold_edition():
    text = say(state(1, today=["SELL: RSI2"]), pnl_pct=-3.21)
    assert "The last close gave a sell signal." in text
    assert text.endswith("You own it, down 3.2 percent. Keep it, but don't add to it.")
    sold = say(state(1), pnl_pct=-3.21, personal=False)
    assert sold.startswith("Apple: the rules say wait.") and "You own" not in sold


def test_events_are_picked_for_the_asset():
    fed = date(2027, 1, 27)
    now = datetime(2027, 1, 26, 12, tzinfo=timezone.utc)
    upcoming = events.calendar({}, now.date(), now.date() + timedelta(days=3))
    event = next_event(upcoming, "BTC/USD", "CRYPTO", now)
    assert event["kind"] == "fed"
    text = " ".join(brief("Bitcoin", "CRYPTO", "USD", state(4), now.date(), event)["sentences"])
    assert "Coming up tomorrow: the Fed rate decision. Wait with new buys until it has passed." in text
    assert next_event(upcoming, "BTC/USD", "CRYPTO", datetime(fed.year, 1, 27, 20, tzinfo=timezone.utc)) is None

    # Quad witching on 2026-12-18 is a US stock market event: not for crypto or Xetra funds.
    upcoming = events.calendar({}, TODAY, TODAY + timedelta(days=3))
    assert next_event(upcoming, "AAPL", "STOCK", NOW)["kind"] == "quad_witching"
    assert next_event(upcoming, "BTC/USD", "CRYPTO", NOW) is None
    assert next_event(upcoming, "EUNL.DE", "ETF", NOW) is None


def test_new_listing_and_no_history():
    s = state(4)
    s["verdict"] |= {"young": True, "action": "HOLD", "headline": "New listing: uptrend since the listing",
                     "scenarios": [], "next_buy": {"price": 120.0, "change": "+4.0%", "rule": "High"}}
    assert say(s) == ("Apple: hold. New listing: uptrend since the listing. Keep what you own, no new buy. "
                      "A daily close above 120.00, 4.0 percent higher, is the next level to watch.")
    s["verdict"] |= {"action": "N/A"}
    assert say(s) == "Apple: not enough price history yet, nothing to act on."


def daily(closes: list[float], end: str, freq: str = "B") -> pd.DataFrame:
    index = pd.date_range(end=end, periods=len(closes), freq=freq, tz="UTC")
    return pd.DataFrame({"high": [c + 1 for c in closes], "low": [c - 1 for c in closes], "close": closes}, index=index)


def test_month_part_uses_finished_months_only():
    rising = daily([100 + i * 0.1 for i in range(300)], "2026-12-14")
    m = month_part(rising, "BUY / HOLD", TODAY)
    assert m["key"] == "2026-11" and m["conflict"] is None
    assert m["sentences"][0] == "Month: the long-term trend is up."
    assert m["sentences"][1].startswith("November closed up ") and m["sentences"][1].endswith("above its 10-month average.")
    assert "daily rules don't confirm" in month_part(rising, "WAIT", TODAY)["conflict"]

    crash = rising.copy()
    crash.loc[crash.index >= "2026-12-01", "close"] = 1.0  # the running month does not count
    assert month_part(crash, "BUY / HOLD", TODAY)["sentences"] == m["sentences"]

    falling = daily([200 - i * 0.1 for i in range(300)], "2026-12-14")
    down = month_part(falling, "BUY / HOLD", TODAY)
    assert "trend is down" in down["sentences"][0] and "be careful with new buys" in down["conflict"]


def test_month_and_week_of_a_new_listing():
    y = daily([100.0] * 60, "2026-12-14")
    assert month_part(y, "HOLD", TODAY)["sentences"] == [
        "Month: no long-term trend yet, that needs 10 finished months.", "November closed unchanged."]
    y = daily([100.0] * 3, "2026-12-14")
    assert "not enough" in month_part(y, "WAIT", TODAY)["sentences"][0]
    assert "not enough" in week_part(y, "STOCK", "USD", TODAY)["sentences"][0]


def test_week_part_ends_on_friday_for_stocks_and_sunday_for_crypto():
    closes = [100.0] * 5 + [101.0, 102.0, 103.0, 104.0, 105.0]  # two weeks, Friday 2026-12-11 last
    stock = daily(closes, "2026-12-11")
    w = week_part(stock, "STOCK", "EUR", date(2026, 12, 12))  # Saturday
    assert w["key"] == "2026-12-07"
    assert w["sentences"] == ["Week: last week rose 5.0 percent and closed near its high.",
                              "The high was 106.00 euros, the low 100.00 euros."]
    assert "not enough" in week_part(stock, "STOCK", "EUR", date(2026, 12, 11))["sentences"][0]  # Friday: still open
    coin = daily([100.0] * 14 + [90.0] * 6, "2026-12-12", freq="D")
    assert week_part(coin, "CRYPTO", "USD", date(2026, 12, 12))["key"] == "2026-11-30"  # Saturday: still open
