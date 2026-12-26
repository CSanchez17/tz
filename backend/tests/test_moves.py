"""Moves on the chart: the arrows are the days the advice itself turned, and the buy price is checked against the rules."""

import numpy as np
import pytest
from test_sell_price import bars, extend, walk

from app.core import holding, moves, young_listing
from app.core.strategies import current_states, verdict
from app.services import holding as service
from app.services.market_hours import coming_month_ends


def day_verdict(b):
    return verdict(current_states(b), float(b["close"].iloc[-1]))


def replay(actions):
    """The trades of auto mode for (time, action) pairs."""
    out, last = [], None
    for ts, a in actions:
        side = {"BUY / HOLD": "BUY", "STAY OUT": "SELL", "KEEP HALF": "HALF"}.get(a)
        if side and side != last and (side == "BUY" or last == "BUY" or last == "HALF" and side == "SELL"):
            out.append((int(ts.timestamp()), side))
            last = side
    return out


@pytest.mark.parametrize("seed", range(4))
def test_arrows_are_the_days_the_advice_turned(seed):
    b = walk(seed, 0.0004)
    got = moves.history(b, "STOCK", False, False)
    seen = [b.iloc[: i + 1] for i in range(199, len(b))]
    assert [(m["time"], m["side"]) for m in got["daily"]] == replay((d.index[-1], day_verdict(d)["action"]) for d in seen)
    for period in ("monthly", "long"):
        # a month end is known as such on its last day, so the advice is read with the month over
        ends = [d for d, n in zip(seen, seen[1:]) if d.index[-1].month != n.index[-1].month]
        states = [(d.index[-1], holding.state(d, "STOCK", False, True)[period]["action"]) for d in ends]
        assert [(m["time"], m["side"]) for m in got[period]] == replay(states)


def test_one_rule_alone_draws_no_arrow_and_broad_funds_are_always_kept():
    b = walk(1, 0.0)
    assert moves.history(b, "ETF", True, False)["long"] == []
    assert moves.history(bars(np.linspace(100, 110, 60)), "STOCK", False, False) == {"daily": [], "monthly": [], "long": []}


def test_buy_price_turns_the_move_to_buy():
    checked = {"daily": 0, "monthly": 0, "long": 0}
    for seed in range(80):
        b = walk(seed, 0.0002 if seed % 2 else -0.0003)
        states = current_states(b)
        rules = service.rules("AAPL", "STOCK", b)
        level = service.buy_prices("AAPL", "STOCK", b, states, day_verdict(b), rules)
        if day_verdict(b)["action"] == "BUY / HOLD":
            assert level["daily"] is None
        elif level["daily"]:
            assert level["daily"]["from"] is None
            assert day_verdict(extend(b, [level["daily"]["price"] * 1.01]))["action"] == "BUY / HOLD", seed
            assert day_verdict(extend(b, [level["daily"]["price"] * 0.985]))["action"] != "BUY / HOLD", seed
            checked["daily"] += 1
        ends = dict(coming_month_ends("AAPL", "STOCK", b.index[-1]))
        for period in ("monthly", "long"):
            if rules[period]["action"] == "BUY / HOLD":
                assert level[period] is None
                continue
            days = ends[level[period]["from"]]
            for factor, expected in ((0.999, False), (1.001, True)):
                later = extend(b, [*[b["close"].iloc[-1]] * (days - 1), level[period]["price"] * factor])
                assert (holding.state(later, "STOCK", False, True)[period]["action"] == "BUY / HOLD") is expected, (seed, period)
            checked[period] += 1
    assert min(checked.values()) >= 5


def test_a_new_listing_is_bought_above_its_high_but_not_above_its_first_day_low():
    b = bars([100, 105, 110, 108, 106, 107, 106, 105, 104, 103] + [104] * 12)
    v = young_listing.analyze(b)["verdict"]
    level = service.buy_prices("AAPL", "STOCK", b, current_states(b), v, service.rules("AAPL", "STOCK", b))
    assert v["action"] in ("HOLD", "WAIT") and level == {"daily": {"price": 110.0, "from": None}, "monthly": None, "long": None}
    low = extend(b, [90])
    v = young_listing.analyze(low)["verdict"]
    assert v["action"] == "STAY OUT" and moves.buy_prices(low, "STOCK", current_states(low), v, service.rules("AAPL", "STOCK", low), [])["daily"] is None
