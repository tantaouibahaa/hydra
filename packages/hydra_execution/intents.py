from uuid import NAMESPACE_URL, uuid5

from hydra_schemas.execution import OrderIntent
from hydra_schemas.signals import MarketSignal


def create_paper_order_intent(
    *,
    signal: MarketSignal,
    token_id: str,
    side: str,
    price: float,
    size: float,
    max_slippage_bps: int = 0,
) -> OrderIntent:
    normalized_side = side.lower()
    if normalized_side not in {"buy", "sell"}:
        raise ValueError("side must be buy or sell")
    intent_id = str(
        uuid5(
            NAMESPACE_URL,
            f"paper-intent:{signal.signal_id}:{token_id}:{normalized_side}:{price}:{size}",
        )
    )
    return OrderIntent(
        intent_id=intent_id,
        market_id=signal.market_id,
        token_id=token_id,
        side=normalized_side,
        price=price,
        size=size,
        mode="paper",
        max_slippage_bps=max_slippage_bps,
        evidence_ids=[signal.signal_id, *signal.source_event_ids],
    )
