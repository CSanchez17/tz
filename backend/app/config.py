from datetime import datetime
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

AssetClass = Literal["STOCK", "ETF", "CRYPTO"]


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

    # Watchlists
    watchlist_stocks: list[str] = ["AAPL", "NVDA", "MSFT"]
    watchlist_etfs: list[str] = ["SPY", "QQQ"]
    watchlist_crypto: list[str] = ["BTC/USD", "ETH/USD"]

    # Playbook / risk thresholds (all tunable for backtests)
    entry_timeframe: Literal["1h"] = "1h"
    account_equity: float = 10_000.0
    max_risk_pct: float = 0.01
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

    # Backtest costs
    fee_bps: float = 1.0
    slippage_bps: float = 2.0

    def watchlist(self) -> dict[str, AssetClass]:
        if self.data_mode == "demo":
            return {"DEMO": "STOCK", "CHOP": "ETF", "BREAKOUT": "ETF", "DEMOCOIN/USD": "CRYPTO"}
        out: dict[str, AssetClass] = {s: "STOCK" for s in self.watchlist_stocks}
        out |= {s: "ETF" for s in self.watchlist_etfs}
        out |= {s: "CRYPTO" for s in self.watchlist_crypto}
        return out


settings = Settings()
