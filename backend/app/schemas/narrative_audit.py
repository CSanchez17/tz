from typing import Literal

from pydantic import BaseModel, Field


class RedFlag(BaseModel):
    claim: str = Field(description="Exact quote from executive, fund or article")
    contradicting_fact: str = Field(description="Verified filing/market figure contradicting it")
    source_url: str = Field(description="URL of the filing or data backing the contradiction")
    severity: Literal["LOW", "MEDIUM", "HIGH"]


class NarrativeAudit(BaseModel):
    symbol: str
    net_sentiment: float = Field(ge=-1.0, le=1.0)
    manipulation_risk: int = Field(ge=1, le=10)
    price_narrative_divergence: Literal[
        "ALIGNED",
        "EUPHORIA_NO_VOLUME",  # possible distribution
        "PANIC_AT_SUPPORT",  # possible accumulation
        "SELL_THE_NEWS",
    ]
    red_flags: list[RedFlag]
    integrity_verdict: Literal["RELIABLE", "CAUTION", "VETO_NARRATIVE_RISK"]
    forensic_summary: str
