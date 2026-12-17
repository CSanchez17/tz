from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://traderz:traderz@localhost:5432/traderz"

    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_paper: bool = True
    finnhub_api_key: str = ""
    sec_user_agent: str = "Traderz research contact@example.com"

    local_llm_base_url: str = "http://localhost:8000/v1"
    local_llm_model: str = "Qwen/Qwen3.8-27B"
    openai_api_key: str = ""
    cloud_llm_model: str = "gpt-6.3-astra"
    monthly_cloud_budget_usd: float = 30.0

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    watchlist_stocks: list[str] = ["SPY", "QQQ", "AAPL", "NVDA"]
    watchlist_crypto: list[str] = ["BTC/USDT", "ETH/USDT"]

    # Risk / playbook thresholds (all tunable for backtests)
    account_equity: float = 10_000.0
    max_risk_pct: float = 0.01
    min_rr: float = 2.5
    min_stop_atr: float = 0.5
    max_extension_atr: float = 2.0
    trigger_rvol: float = 1.5
    pullback_rvol: float = 1.0
    audit_rvol: float = 2.0
    veto_manipulation_risk: int = 7


settings = Settings()
