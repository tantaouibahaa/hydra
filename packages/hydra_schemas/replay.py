from datetime import datetime

from pydantic import BaseModel, Field

from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.execution import OrderIntent
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent


class ReplayWindow(BaseModel):
    replay_id: str
    market_id: str
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    market: CanonicalMarket | None = None
    source_events: list[SourceEvent] = Field(default_factory=list)
    market_states: list[ExecutableMarketState] = Field(default_factory=list)
    links: list[MarketSourceLink] = Field(default_factory=list)
    signals: list[MarketSignal] = Field(default_factory=list)
    paper_intents: list[OrderIntent] = Field(default_factory=list)
    snapshot_ids: list[str] = Field(default_factory=list)
    anchor_source_event_id: str | None = None
