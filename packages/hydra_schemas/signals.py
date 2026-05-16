from datetime import datetime

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class MarketSignal(BaseModel):
    signal_id: str
    strategy: str
    market_id: str
    source_event_ids: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=utc_now)
    decision_time: datetime | None = None
    direction: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    uncertainty_reason: str | None = None
    fair_value_estimate: float | None = None
    best_bid: float | None = None
    best_ask: float | None = None
    size_adjusted_fill_price: float | None = None
    spread: float | None = None
    fees_estimate: float | None = None
    expected_value_after_costs: float | None = None
    recommended_action: str = "review"
    paper_order_intent_id: str | None = None

