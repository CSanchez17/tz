"""Practice account ("credits" on the Game page): pretend money in the base currency. The user buys and sells by hand, or lets
the app do it (services/auto_trade.py).

Everything is worked out from the list of trades. A trade is made at the latest hourly close, also while the exchange is
closed, with the fees and slippage of the backtests. No order goes to a broker.
An index is traded at its own level, as if it could be bought.
"""

import threading

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import AssetClass, settings, symbol_info
from app.db.models import PracticeTrade, User
from app.services.market_provider import get_bars
from app.services.positions import to_base
from app.services.quotes import quotes

START_VALUE = 12_000.0  # 1,000 for each asset of the default watchlist
SPLIT = 0.05  # a saved daily close that moved by more: the source re-based its prices after a split
_lock = threading.Lock()  # two quick clicks must not spend the same money twice


class PracticeError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def trading_cost() -> float:
    return (settings.fee_bps + settings.slippage_bps) / 10_000


def split_factor(daily: pd.DataFrame, day, close: float) -> float:
    """Shares owned today for each share bought when the daily close of `day` was `close`. After a split the source
    divides all older prices."""
    now = daily["close"][daily.index.normalize() == pd.Timestamp(day, tz="UTC")]
    factor = close / float(now.iloc[-1]) if not now.empty else 1.0
    return factor if abs(factor - 1) > SPLIT else 1.0


def replay(db: Session, user_id: int) -> tuple[float, dict[str, dict], list[dict]]:
    """Cash, open holdings and all trades with the result of each sale, oldest first."""
    cash, held, out = START_VALUE, {}, []
    bars: dict[str, pd.DataFrame] = {}
    q = select(PracticeTrade).where(PracticeTrade.user_id == user_id)
    for t in db.scalars(q.order_by(PracticeTrade.at, PracticeTrade.id)):
        if t.symbol not in bars:
            bars[t.symbol] = get_bars(t.symbol, t.asset_class, "1d", 1500)  # type: ignore[arg-type]
        shares = t.shares * split_factor(bars[t.symbol], t.ref_day, t.ref_close)
        row = t.to_dict() | {"result": None, "result_pct": None}
        if t.side == "BUY":
            h = held.setdefault(t.symbol, {"asset_class": t.asset_class, "shares": 0.0, "cost": 0.0})
            h["shares"] += shares
            h["cost"] += t.amount
            cash -= t.amount
        else:
            h = held[t.symbol]
            part = min(shares / h["shares"], 1.0)
            cost = h["cost"] * part
            row |= {"result": round(t.amount - cost, 2), "result_pct": round((t.amount / cost - 1) * 100, 2)}
            h["shares"] -= shares
            h["cost"] -= cost
            cash += t.amount
            if part > 1 - 1e-9:
                del held[t.symbol]
        out.append(row)
    return cash, held, out


def held_class(db: Session, user_id: int, symbol: str) -> AssetClass | None:
    q = select(PracticeTrade.asset_class).where(PracticeTrade.user_id == user_id, PracticeTrade.symbol == symbol)
    return db.scalar(q.limit(1))  # type: ignore[return-value]


def trade(db: Session, user_id: int, symbol: str, asset_class: AssetClass, side: str, amount: float | None,
          share: float | None, reason: str | None = None) -> None:
    """BUY for `amount` of the base currency, costs included, or SELL a `share` (0 to 1) of what is held. `reason`: why the
    app made the trade, None for the user's own."""
    quote = quotes({symbol: asset_class})[symbol]
    if not quote or quote["stale"]:
        raise PracticeError(503, f"No current price for {symbol}. Try again in a moment.")
    rate = to_base(1.0, symbol_info(symbol, asset_class)["currency"])
    if rate is None:
        raise PracticeError(400, f"{symbol} is not quoted in USD or EUR.")
    daily = get_bars(symbol, asset_class, "1d", 5)
    price = quote["last"]
    with _lock:
        cash, held, _ = replay(db, user_id)
        if side == "BUY":
            if not amount:
                raise PracticeError(400, "Enter how much to buy.")
            if amount > cash + 0.005:
                raise PracticeError(400, f"Not enough pretend money: {cash:,.2f} {settings.base_currency} left.")
            amount = min(amount, cash)
            shares = amount / rate / (price * (1 + trading_cost()))
        else:
            if symbol not in held:
                raise PracticeError(400, f"You do not hold {symbol}.")
            shares = held[symbol]["shares"] * (share or 1.0)
            amount = shares * price * (1 - trading_cost()) * rate
        db.add(PracticeTrade(user_id=user_id, symbol=symbol, asset_class=asset_class, side=side, price=price, shares=shares,
                             amount=amount, reason=reason, ref_day=daily.index[-1].date(), ref_close=float(daily["close"].iloc[-1])))
        db.commit()


def overview(db: Session, user_id: int) -> dict:
    cash, held, trades = replay(db, user_id)
    prices = quotes({s: h["asset_class"] for s, h in held.items()}) if held else {}
    rows, total = [], cash
    for symbol, h in sorted(held.items()):
        currency = symbol_info(symbol, h["asset_class"])["currency"]
        quote = prices.get(symbol)
        value = to_base(h["shares"] * quote["last"], currency) if quote else None
        total += h["cost"] if value is None else value
        rows.append({"symbol": symbol, "shares": h["shares"], "currency": currency, "last": quote["last"] if quote else None,
                     "cost": round(h["cost"], 2), "value": None if value is None else round(value, 2),
                     "pnl": None if value is None else round(value - h["cost"], 2),
                     "pnl_pct": None if value is None else round((value / h["cost"] - 1) * 100, 2)})
    user = db.get(User, user_id)
    return {"auto": bool(user and user.auto_trade), "currency": settings.base_currency, "start_value": START_VALUE, "cash": round(cash, 2), "total": round(total, 2),
            "pnl": round(total - START_VALUE, 2), "pnl_pct": round((total / START_VALUE - 1) * 100, 2),
            "cost_pct": round(trading_cost() * 100, 3), "holdings": rows, "trades": trades[::-1]}
