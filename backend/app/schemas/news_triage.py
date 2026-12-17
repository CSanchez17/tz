from pydantic import BaseModel, Field


class NewsTriage(BaseModel):
    sentiment: float = Field(ge=-1.0, le=1.0, description="Net sentiment of the news flow")
    catalysts: list[str] = Field(description="Tags: earnings, guidance, m&a, legal, macro, product, insider, other")
    hype: bool = Field(description="True if coverage is promotional or unsupported by facts")
    summary: str = Field(description="Max 3 sentences, facts only")
