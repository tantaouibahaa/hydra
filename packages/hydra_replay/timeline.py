import hashlib
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.execution import OrderIntent
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.replay import ReplayWindow
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent
from hydra_storage.local_metadata import LocalMetadataStore


def build_replay_window(
    *,
    market: CanonicalMarket,
    source_events: list[SourceEvent] | None = None,
    market_states: list[ExecutableMarketState] | None = None,
    links: list[MarketSourceLink] | None = None,
    signals: list[MarketSignal] | None = None,
    paper_intents: list[OrderIntent] | None = None,
) -> ReplayWindow:
    source_events = sorted(source_events or [], key=lambda event: event.received_at)
    market_states = sorted(market_states or [], key=lambda state: state.observed_at)
    signals = sorted(signals or [], key=lambda signal: signal.generated_at)
    paper_intents = sorted(paper_intents or [], key=lambda intent: intent.created_at)
    timestamps: list[datetime] = [
        *[event.received_at for event in source_events],
        *[state.observed_at for state in market_states],
        *[signal.generated_at for signal in signals],
        *[intent.created_at for intent in paper_intents],
    ]
    replay_id = replay_window_id(
        market_id=market.market_id,
        source_events=source_events,
        market_states=market_states,
        signals=signals,
        paper_intents=paper_intents,
    )
    return ReplayWindow(
        replay_id=replay_id,
        market_id=market.market_id,
        opened_at=min(timestamps) if timestamps else None,
        closed_at=max(timestamps) if timestamps else None,
        market=market,
        source_events=source_events,
        market_states=market_states,
        links=links or [],
        signals=signals,
        paper_intents=paper_intents,
        snapshot_ids=[state.snapshot_id for state in market_states if state.snapshot_id],
        anchor_source_event_id=source_events[0].source_event_id if source_events else None,
    )


def replay_window_id(
    *,
    market_id: str,
    source_events: list[SourceEvent],
    market_states: list[ExecutableMarketState],
    signals: list[MarketSignal],
    paper_intents: list[OrderIntent],
) -> str:
    """Content-addressed id: same artifacts give the same id; any different artifact changes it."""
    parts = sorted(
        [
            *[f"source:{event.source_event_id}" for event in source_events],
            *[
                f"state:{state.snapshot_id or ''}:{state.token_id}:"
                f"{state.observed_at.isoformat()}:{state.requested_size}"
                for state in market_states
            ],
            *[f"signal:{signal.signal_id}" for signal in signals],
            *[f"intent:{intent.intent_id}" for intent in paper_intents],
        ]
    )
    digest = hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
    return str(uuid5(NAMESPACE_URL, f"replay:{market_id}:{digest}"))


def build_replay_window_from_local_metadata(
    *,
    store: LocalMetadataStore,
    market_id: str,
) -> ReplayWindow:
    markets = [market for market in store.list_canonical_markets() if market.market_id == market_id]
    if not markets:
        raise ValueError(f"market {market_id} was not found in local metadata")
    market = markets[-1]

    market_states = [
        state for state in store.list_executable_market_states() if state.market_id == market_id
    ]
    links = [link for link in store.list_market_source_links() if link.market_id == market_id]
    signals = [signal for signal in store.list_signals() if signal.market_id == market_id]
    paper_intents = [
        intent for intent in store.list_order_intents() if intent.market_id == market_id
    ]

    referenced_source_ids = {
        *[link.source_event_id for link in links],
        *[source_event_id for signal in signals for source_event_id in signal.source_event_ids],
    }
    # Only events that were actually linked to this market belong in its window.
    source_events = [
        event
        for event in store.list_source_events()
        if event.source_event_id in referenced_source_ids
    ]

    return build_replay_window(
        market=market,
        source_events=source_events,
        market_states=market_states,
        links=links,
        signals=signals,
        paper_intents=paper_intents,
    )
