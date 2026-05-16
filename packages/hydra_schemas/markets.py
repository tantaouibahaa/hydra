from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CanonicalMarket(BaseModel):
    market_id: str
    raw_event_id: str | None = None
    polymarket_event_id: str | None = None
    condition_id: str | None = None
    token_ids: list[str] = Field(default_factory=list)
    slug: str | None = None
    question: str
    description: str | None = None
    rules_text: str | None = None
    resolution_source: str | None = None
    end_time: datetime | None = None
    category: str | None = None
    active: bool | None = None
    closed: bool | None = None
    negative_risk: bool | None = None
    tick_size: str | None = None
    fee_config: dict[str, Any] = Field(default_factory=dict)
    taker_order_delay: int | None = None
    group_key: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)

