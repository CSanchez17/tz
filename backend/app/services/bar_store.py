"""Closed OHLCV bars kept in the database (table price_bars), so the data source is only asked for new bars."""

import pandas as pd
from sqlalchemy import delete, insert, select

from app.db import session as db_session
from app.db.models import PriceBar

COLUMNS = ["open", "high", "low", "close", "volume"]


def load(symbol: str, timeframe: str) -> pd.DataFrame:
    with db_session.SessionLocal() as db:
        rows = db.execute(
            select(PriceBar.ts, *(getattr(PriceBar, c) for c in COLUMNS))
            .where(PriceBar.symbol == symbol, PriceBar.timeframe == timeframe)
            .order_by(PriceBar.ts)
        ).all()
    index = pd.DatetimeIndex([r[0] for r in rows])
    index = index.tz_convert("UTC") if index.tz else index.tz_localize("UTC")  # SQLite drops tzinfo; values are UTC
    return pd.DataFrame([r[1:] for r in rows], columns=COLUMNS, index=index, dtype=float)


def save(symbol: str, timeframe: str, df: pd.DataFrame, replace_all: bool = False) -> None:
    """Store `df`, replacing stored bars from its first bar on (or every stored bar with `replace_all`)."""
    if df.empty:
        return
    where = [PriceBar.symbol == symbol, PriceBar.timeframe == timeframe]
    if not replace_all:
        where.append(PriceBar.ts >= df.index[0].to_pydatetime())
    rows = [
        {"symbol": symbol, "timeframe": timeframe, "ts": ts.to_pydatetime(), **{c: float(row[c]) for c in COLUMNS}}
        for ts, row in df[COLUMNS].iterrows()
    ]
    with db_session.SessionLocal() as db, db.begin():
        db.execute(delete(PriceBar).where(*where))
        db.execute(insert(PriceBar), rows)
