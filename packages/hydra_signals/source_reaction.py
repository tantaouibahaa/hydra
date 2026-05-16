from uuid import NAMESPACE_URL, uuid5

from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent


def build_source_reaction_signal(
    *,
    source_event: SourceEvent,
    market: CanonicalMarket,
    link: MarketSourceLink,
    market_state: ExecutableMarketState | None = None,
) -> MarketSignal:
    signal_id = str(
        uuid5(
            NAMESPACE_URL,
            f"source-reaction:{source_event.source_event_id}:{market.market_id}:{link.score}",
        )
    )
    uncertainty = None
    if link.requires_manual_review:
        uncertainty = "source-market link requires manual review"
    elif market_state and market_state.display_price_risky:
        uncertainty = "wide spread makes displayed odds unreliable"

    spread = market_state.spread if market_state else None
    return MarketSignal(
        signal_id=signal_id,
        strategy="source_reaction",
        market_id=market.market_id,
        source_event_ids=[source_event.source_event_id],
        direction=None,
        confidence=link.score,
        uncertainty_reason=uncertainty,
        best_bid=market_state.best_bid if market_state else None,
        best_ask=market_state.best_ask if market_state else None,
        size_adjusted_fill_price=market_state.buy_fill_price if market_state else None,
        spread=spread,
        fees_estimate=None,
        expected_value_after_costs=None,
        recommended_action="review",
    )
