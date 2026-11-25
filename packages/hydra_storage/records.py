"""Registry of every metadata record type Hydra persists.

Each record type has a stable key so that re-running a pipeline stage is idempotent: the
JSONL store skips rows whose key and content are unchanged and readers keep the latest
version per key; the Postgres store upserts on the same key.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from hydra_schemas.books import ExecutableMarketState, OrderBookSnapshot
from hydra_schemas.discrepancies import Discrepancy
from hydra_schemas.domains import DomainMarketCandidate
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.execution import FillAttribution, OrderIntent, SimulatedFill
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.replay import ReplayWindow
from hydra_schemas.rules import ParsedRule
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent
from hydra_schemas.trades import HolderPosition, MarketTrade
from hydra_signals.baskets import BasketQuote


@dataclass(frozen=True)
class RecordSpec:
    name: str
    model: type[BaseModel]
    key: Callable[[Any], str]
    market_id: Callable[[Any], str | None]
    recorded_at: Callable[[Any], datetime | None]
    # Immutable records keep their first version (a re-run never rewrites creation times);
    # mutable ones (markets, rules, attributions...) are upserted.
    immutable: bool = True

    @property
    def filename(self) -> str:
        return f"{self.name}.jsonl"


def _none(_: Any) -> None:
    return None


def _state_key(item: ExecutableMarketState | OrderBookSnapshot) -> str:
    size = getattr(item, "requested_size", "")
    return f"{item.token_id}:{item.observed_at.isoformat()}:{size}"


SPECS: dict[str, RecordSpec] = {
    spec.name: spec
    for spec in (
        RecordSpec(
            "raw_events",
            RawEventEnvelope,
            key=lambda r: r.event_id,
            market_id=_none,
            recorded_at=lambda r: r.received_at,
        ),
        RecordSpec(
            "canonical_markets",
            CanonicalMarket,
            key=lambda r: r.market_id,
            market_id=lambda r: r.market_id,
            recorded_at=_none,
            immutable=False,
        ),
        RecordSpec(
            "parsed_rules",
            ParsedRule,
            key=lambda r: r.market_id,
            market_id=lambda r: r.market_id,
            recorded_at=_none,
            immutable=False,
        ),
        RecordSpec(
            "book_snapshots",
            OrderBookSnapshot,
            key=lambda r: r.snapshot_id or _state_key(r),
            market_id=lambda r: r.market_id,
            recorded_at=lambda r: r.observed_at,
        ),
        RecordSpec(
            "executable_market_states",
            ExecutableMarketState,
            key=_state_key,
            market_id=lambda r: r.market_id,
            recorded_at=lambda r: r.observed_at,
        ),
        RecordSpec(
            "source_events",
            SourceEvent,
            key=lambda r: r.source_event_id,
            market_id=_none,
            recorded_at=lambda r: r.received_at,
        ),
        RecordSpec(
            "market_source_links",
            MarketSourceLink,
            key=lambda r: f"{r.source_event_id}:{r.market_id}",
            market_id=lambda r: r.market_id,
            recorded_at=_none,
        ),
        RecordSpec(
            "signals",
            MarketSignal,
            key=lambda r: r.signal_id,
            market_id=lambda r: r.market_id,
            recorded_at=lambda r: r.generated_at,
        ),
        RecordSpec(
            "order_intents",
            OrderIntent,
            key=lambda r: r.intent_id,
            market_id=lambda r: r.market_id,
            recorded_at=lambda r: r.created_at,
        ),
        RecordSpec(
            "simulated_fills",
            SimulatedFill,
            key=lambda r: r.fill_id,
            market_id=lambda r: r.market_id,
            recorded_at=lambda r: r.simulated_at,
        ),
        RecordSpec(
            "fill_attributions",
            FillAttribution,
            key=lambda r: r.fill_id,
            market_id=lambda r: r.market_id,
            recorded_at=_none,
            immutable=False,
        ),
        RecordSpec(
            "trades",
            MarketTrade,
            key=lambda r: r.trade_id,
            market_id=lambda r: r.condition_id,
            recorded_at=lambda r: r.observed_at,
        ),
        RecordSpec(
            "holders",
            HolderPosition,
            key=lambda r: r.holder_id,
            market_id=_none,
            recorded_at=_none,
        ),
        RecordSpec(
            "domain_market_candidates",
            DomainMarketCandidate,
            key=lambda r: f"{r.domain_id}:{r.market_id}",
            market_id=lambda r: r.market_id,
            recorded_at=_none,
            immutable=False,
        ),
        RecordSpec(
            "discrepancies",
            Discrepancy,
            key=lambda r: r.discrepancy_id,
            market_id=lambda r: r.market_ids[0] if r.market_ids else None,
            recorded_at=lambda r: r.observed_at,
        ),
        RecordSpec(
            "basket_quotes",
            BasketQuote,
            key=lambda r: r.quote_id,
            market_id=_none,
            recorded_at=lambda r: r.observed_at,
        ),
        RecordSpec(
            "replay_windows",
            ReplayWindow,
            key=lambda r: r.replay_id,
            market_id=lambda r: r.market_id,
            recorded_at=lambda r: r.opened_at,
            immutable=False,
        ),
    )
}


def spec_for(record_type: str) -> RecordSpec:
    try:
        return SPECS[record_type]
    except KeyError as exc:
        raise ValueError(f"unknown record type: {record_type}") from exc
