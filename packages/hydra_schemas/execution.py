from datetime import datetime

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class OrderIntent(BaseModel):
    intent_id: str
    market_id: str
    token_id: str
    side: str
    price: float = Field(ge=0.0, le=1.0)
    size: float = Field(gt=0.0)
    mode: str = "paper"
    max_slippage_bps: int = 0
    evidence_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

