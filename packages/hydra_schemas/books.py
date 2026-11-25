from datetime import datetime

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class BookLevel(BaseModel):
    price: float = Field(ge=0.0, le=1.0)
    size: float = Field(ge=0.0)


class OrderBookSnapshot(BaseModel):
    snapshot_id: str | None = None
    market_id: str | None = None
    token_id: str
    observed_at: datetime = Field(default_factory=utc_now)
    bids: list[BookLevel] = Field(default_factory=list)
    asks: list[BookLevel] = Field(default_factory=list)
    raw_event_id: str | None = None
    book_hash: str | None = None
    tick_size: float | None = None


class ExecutableMarketState(BaseModel):
    snapshot_id: str | None = None
    market_id: str | None = None
    token_id: str
    observed_at: datetime
    best_bid: float | None = None
    best_ask: float | None = None
    synthetic_midpoint: float | None = None
    spread: float | None = None
    buy_fill_price: float | None = None
    sell_fill_price: float | None = None
    requested_size: float
    display_price_risky: bool = False
    depth_available_for_buy: bool = False
    depth_available_for_sell: bool = False
