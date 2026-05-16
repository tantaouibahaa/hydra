from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.execution import OrderIntent
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.replay import ReplayWindow
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent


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
    replay_id = str(uuid5(NAMESPACE_URL, f"replay:{market.market_id}:{len(timestamps)}"))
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
    )
