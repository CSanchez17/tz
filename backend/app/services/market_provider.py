"""OHLCV providers. Return DataFrame[open, high, low, close, volume] with a UTC DatetimeIndex."""

import pandas as pd


def fetch_crypto(symbol: str, timeframe: str = "1h", limit: int = 500, exchange: str = "kraken") -> pd.DataFrame:
    import ccxt

    ex = getattr(ccxt, exchange)()
    rows = ex.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    df.index = pd.to_datetime(df.pop("ts"), unit="ms", utc=True)
    return df


def fetch_stock_dev(symbol: str, interval: str = "1h", period: str = "60d") -> pd.DataFrame:
    """yfinance, for development only (unofficial, not for commercial use)."""
    import yfinance as yf

    df = yf.download(symbol, interval=interval, period=period, auto_adjust=False, progress=False, multi_level_index=False)
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    df.index = df.index.tz_convert("UTC") if df.index.tz else df.index.tz_localize("UTC")
    return df


def fetch_stock(symbol: str, timeframe: str = "1Hour") -> pd.DataFrame:
    """TODO Phase 1: Alpaca (Algo Trader Plus, full-market volume) or Massive."""
    raise NotImplementedError
