from datetime import datetime
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

AssetClass = Literal["STOCK", "ETF", "INDEX", "CRYPTO"]

# Display names for the default watchlist. Exchange and currency follow from the ticker suffix (see symbol_info).
SYMBOL_NAMES = {
    "AAPL": "Apple",
    "NVDA": "NVIDIA",
    "MSFT": "Microsoft",
    "SPCX": "SpaceX",
    "ANT": "Anthropic",
    "SPY": "SPDR S&P 500 ETF (fund, about 1/10 of SPX)",
    "QQQ": "Invesco QQQ (Nasdaq-100)",
    "EUNL.DE": "iShares Core MSCI World UCITS ETF USD (Acc)",
    "SXR8.DE": "iShares Core S&P 500 UCITS ETF (fund, EUR)",
    "^GSPC": "S&P 500 index (SPX)",
    "BTC/USD": "Bitcoin",
    "ETH/USD": "Ether",
}
# Broad indices and funds that track them. The pullback rule was reliable only on these, so only they get day-trade advice.
BROAD_INDEX = {
    "^GSPC", "SPY", "VOO", "IVV", "SXR8.DE", "QQQ", "DIA", "IWM", "VTI", "VT", "URTH", "EUNL.DE", "EFA", "EEM", "^GDAXI",
}
# yfinance suffix -> (exchange calendar, display exchange, quote currency)
EXCHANGES = {
    ".DE": ("XETR", "Xetra", "EUR"),
}


def symbol_info(symbol: str, asset_class: str) -> dict:
    """Name, exchange and quote currency of a watchlist symbol."""
    calendar, exchange, currency = "XNYS", "US", "USD"
    for suffix, info in EXCHANGES.items():
        if symbol.endswith(suffix):
            calendar, exchange, currency = info
    if asset_class == "CRYPTO":
        calendar, exchange, currency = "24/7", "Crypto", symbol.split("/")[-1]
    elif symbol.startswith("^"):
        exchange = "Index"
    return {"name": SYMBOL_NAMES.get(symbol, symbol), "exchange": exchange, "currency": currency, "calendar": calendar}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "demo" uses deterministic synthetic data and needs no API keys (used by e2e tests).
    data_mode: Literal["live", "demo"] = "live"
    demo_now: datetime | None = None  # pins the demo clock so e2e runs are deterministic
    database_url: str = "postgresql+psycopg://traderz:traderz@localhost:8502/traderz"
    frontend_dist: str = "../frontend/dist"

    # Market data / brokers
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_feed: Literal["sip", "iex"] = "sip"
    twelve_data_api_key: str = ""  # second source for daily US prices (services/backup_prices.py)
    finnhub_api_key: str = ""
    sec_user_agent: str = "Traderz research admin@example.com"
    crypto_exchange: str = "kraken"

    # Local LLM for news triage (OpenAI-compatible server). Off until the GPUs are free.
    local_llm_enabled: bool = False
    local_llm_base_url: str = "http://localhost:8000/v1"
    local_llm_model: str = "Qwen/Qwen3.8-27B"

    # Cloud narrative audit
    # "simulated" = deterministic rule-based audit, no API key and no cost (default until a key is configured)
    audit_provider: Literal["simulated", "anthropic", "openai"] = "simulated"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    openai_api_key: str = ""
    openai_model: str = "gpt-6.3-astra"
    monthly_cloud_budget_usd: float = 30.0
    filing_max_chars: int = 400_000  # ~100k tokens, keeps requests far below the 272k long-context price tier

    # Alerts / triggers
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    webhook_secret: str = ""
    scheduler_enabled: bool = False
    scan_interval_minutes: int = 15
    market_scan: bool = True  # daily search of all US stocks for the setups on trial; always off with AUTH_MODE=on

    # Watchlists
    watchlist_stocks: list[str] = ["AAPL", "NVDA", "MSFT", "SPCX", "ANT"]
    watchlist_etfs: list[str] = ["SPY", "QQQ", "EUNL.DE", "SXR8.DE"]  # .DE = Xetra listing, quoted in EUR
    watchlist_indices: list[str] = ["^GSPC"]  # reference only: an index is not tradable
    watchlist_crypto: list[str] = ["BTC/USD", "ETH/USD"]

    # Playbook / risk thresholds (all tunable for backtests)
    entry_timeframe: Literal["1h"] = "1h"
    account_equity: float = 10_000.0
    max_risk_pct: float = 0.01
    base_currency: str = "EUR"  # portfolio weights and currency risk are measured in this currency
    rebalance_band_pp: float = 5.0  # rebalance when a weight drifts this many percentage points from its target
    plan_risk_pct: float = 1.0  # % of capital at risk per buy plan (sizes the largest position)
    min_rr: float = 2.5
    min_stop_atr: float = 0.5
    max_extension_atr: float = 2.0
    trigger_rvol: float = 1.5
    pullback_rvol: float = 1.0
    pullback_bars: int = 3
    value_touch_atr: float = 0.5
    stop_buffer_atr: float = 0.25
    signal_expiry_bars: int = 24
    audit_rvol: float = 2.0
    veto_manipulation_risk: int = 7
    earnings_block_days: int = 2
    macro_block_hours: int = 4
    macro_events: list[str] = []  # ISO-8601 UTC times of CPI/FOMC/NFP releases, e.g. ["2027-01-13T13:30:00Z"]

    # Keep/sell advice and exit plans per position. Personal advice: fine for private use, but turn it off in an
    # edition used by other people (docs/MONETIZATION.md §2).
    personal_advice: bool = True

    # Accounts (docs/USER_MANAGEMENT.md). "off": single-user install, no sign-in. "on": every user signs in.
    auth_mode: Literal["off", "on"] = "off"
    public_url: str = "http://localhost:8500"  # base of links in emails; https:// makes the session cookie Secure
    search_indexing: bool = False  # true: search engines and AI crawlers may list the start page and track record
    session_days: int = 30
    # Who runs the sold edition, shown in the imprint and the legal pages (drafts until a lawyer checks them)
    legal_name: str = ""
    legal_address: str = ""
    legal_email: str = ""
    admin_emails: list[str] = []  # accounts that get the admin role at sign-in, e.g. ["me@example.com"]
    terms_version: str = "2026-12-21"  # version of the terms + privacy policy a new user accepts
    smtp_host: str = ""  # empty: mails are not sent (demo mode keeps them for the e2e tests)
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Traderz <no-reply@localhost>"

    # Backtest costs
    fee_bps: float = 1.0
    slippage_bps: float = 2.0

    def watchlist(self) -> dict[str, AssetClass]:
        if self.data_mode == "demo":
            return {"DEMO": "STOCK", "CHOP": "ETF", "BREAKOUT": "ETF", "DEMOCOIN/USD": "CRYPTO"}
        out: dict[str, AssetClass] = {s: "STOCK" for s in self.watchlist_stocks}
        out |= {s: "ETF" for s in self.watchlist_etfs}
        out |= {s: "INDEX" for s in self.watchlist_indices}
        out |= {s: "CRYPTO" for s in self.watchlist_crypto}
        return out


settings = Settings()
