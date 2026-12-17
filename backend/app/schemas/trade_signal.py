from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.config import AssetClass

Action = Literal["LONG", "SHORT"]


class TradeSignal(BaseModel):
    symbol: str
    asset_class: AssetClass
    timeframe: str = Field(description="Entry timeframe, e.g. 1h")
    bar_ts: datetime = Field(description="Open time of the trigger bar (UTC)")
    action: Action
    when_to_act: str = Field(description="Candle-close rule and validity window")
    entry_zone: tuple[float, float]
    stop_loss: float
    take_profit_1: float
    take_profit_2: float
    confidence: int = Field(ge=1, le=10)
    theoretical_basis: str
    three_reasons_to_fail: list[str] = Field(min_length=3, max_length=3)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def entry(self) -> float:
        return sum(self.entry_zone) / 2

    @model_validator(mode="after")
    def _check_levels(self) -> "TradeSignal":
        lo, hi = self.entry_zone
        if lo > hi:
            raise ValueError("entry_zone must be (low, high)")
        if self.action == "LONG" and not (self.stop_loss < lo and hi < self.take_profit_1 <= self.take_profit_2):
            raise ValueError("LONG requires stop < entry < TP1 <= TP2")
        if self.action == "SHORT":
            if self.asset_class == "CRYPTO":
                raise ValueError("Crypto spot is LONG-only")
            if not (self.stop_loss > hi and lo > self.take_profit_1 >= self.take_profit_2):
                raise ValueError("SHORT requires stop > entry > TP1 >= TP2")
        return self
