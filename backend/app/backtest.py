"""Walk-forward backtest of the playbook on historical bars.

    python -m app.backtest SPY --asset-class ETF --bars 3000
    python -m app.backtest SPY --asset-class ETF --strategies   # daily technical-analysis strategies

Each 1h bar only sees closed 1h bars up to itself and daily bars up to the previous day (no lookahead).
"""

import argparse
import json

import pandas as pd

from app.config import AssetClass, settings
from app.core.indicators import add_features
from app.core.outcome import metrics, simulate
from app.core.playbook import build_signal
from app.core.risk_engine import evaluate
from app.services.market_provider import get_bars


def run(symbol: str, asset_class: AssetClass, daily: pd.DataFrame, intraday: pd.DataFrame, warmup: int = 220) -> dict:
    daily, intraday = add_features(daily), add_features(intraday)
    cost = settings.fee_bps + settings.slippage_bps
    rs: list[float] = []
    trades: list[dict] = []
    busy_until: pd.Timestamp | None = None
    day_index = daily.index.normalize()

    for i in range(warmup, len(intraday) - 1):
        ts = intraday.index[i]
        if busy_until is not None and ts <= busy_until:
            continue
        d = daily[day_index < ts.normalize()]
        if len(d) < 200:
            continue
        ev = build_signal(symbol, asset_class, d, intraday.iloc[: i + 1])
        if ev.signal is None or not evaluate(ev.signal, float(intraday["atr14"].iloc[i])).approved:
            continue
        res = simulate(ev.signal, intraday.iloc[i + 1 :], settings.signal_expiry_bars, cost)
        busy_until = res.exit_ts
        if res.r is not None:
            rs.append(res.r)
            trades.append({"ts": str(ts), "action": ev.signal.action, "outcome": res.outcome, "r": round(res.r, 2)})

    first, last = intraday["close"].iloc[warmup], intraday["close"].iloc[-1]
    return {
        "symbol": symbol,
        "period": [str(intraday.index[warmup]), str(intraday.index[-1])],
        **metrics(rs),
        "buy_and_hold_pct": round(float(last / first - 1) * 100, 2),
        "trades_list": trades,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbol")
    p.add_argument("--asset-class", default="STOCK", choices=["STOCK", "ETF", "INDEX", "CRYPTO"])
    p.add_argument("--bars", type=int, default=3000, help="number of 1h bars")
    p.add_argument("--show-trades", action="store_true")
    p.add_argument("--strategies", action="store_true", help="backtest the daily technical-analysis strategies instead")
    p.add_argument("--days", type=int, default=1500, help="daily bars for --strategies")
    a = p.parse_args()
    if a.strategies:
        from app.core.strategies import STRATEGIES, backtest

        daily = get_bars(a.symbol, a.asset_class, "1d", a.days)
        print(json.dumps([backtest(daily, s.id) for s in STRATEGIES], indent=2))
        return
    daily = get_bars(a.symbol, a.asset_class, "1d", a.bars // 6 + 260)
    intraday = get_bars(a.symbol, a.asset_class, "1h", a.bars)
    out = run(a.symbol, a.asset_class, daily, intraday)
    if not a.show_trades:
        out.pop("trades_list")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
