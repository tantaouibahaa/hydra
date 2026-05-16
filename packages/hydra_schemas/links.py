from pydantic import BaseModel, Field


class MarketSourceLink(BaseModel):
    source_event_id: str
    market_id: str
    score: float = Field(ge=0.0, le=1.0)
    matched_terms: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    requires_manual_review: bool = True

