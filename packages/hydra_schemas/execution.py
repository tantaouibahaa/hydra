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


class SimulatedFill(BaseModel):
    fill_id: str
    intent_id: str
    market_id: str
    token_id: str
    side: str
    status: str
    requested_price: float = Field(ge=0.0, le=1.0)
    requested_size: float = Field(gt=0.0)
    fill_price: float | None = Field(default=None, ge=0.0, le=1.0)
    filled_size: float = Field(default=0.0, ge=0.0)
    reason: str | None = None
    simulated_at: datetime = Field(default_factory=utc_now)


class FillAttribution(BaseModel):
    fill_id: str
    intent_id: str
    market_id: str
    token_id: str
    side: str
    status: str
    entry_price: float | None = Field(default=None, ge=0.0, le=1.0)
    mark_price: float | None = Field(default=None, ge=0.0, le=1.0)
    filled_size: float = Field(default=0.0, ge=0.0)
    mark_to_market_pnl: float | None = None
    basis: str
