from uuid import NAMESPACE_URL, uuid5

from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.execution import OrderIntent, SimulatedFill


def simulate_order_intent(
    *,
    intent: OrderIntent,
    market_state: ExecutableMarketState,
) -> SimulatedFill:
    _validate_intent_against_state(intent, market_state)

    side = intent.side.lower()
    if side == "buy":
        fill_price = market_state.buy_fill_price
        if fill_price is None:
            return _rejected(intent, "insufficient ask depth")
        max_price = intent.price * (1 + intent.max_slippage_bps / 10_000)
        if fill_price > max_price:
            return _rejected(
                intent, f"buy fill price {fill_price:.4f} exceeds limit {max_price:.4f}"
            )
    elif side == "sell":
        fill_price = market_state.sell_fill_price
        if fill_price is None:
            return _rejected(intent, "insufficient bid depth")
        min_price = intent.price * (1 - intent.max_slippage_bps / 10_000)
        if fill_price < min_price:
            return _rejected(
                intent, f"sell fill price {fill_price:.4f} below limit {min_price:.4f}"
            )
    else:
        raise ValueError("intent side must be buy or sell")

    return SimulatedFill(
        fill_id=_fill_id(intent, market_state, "filled"),
        intent_id=intent.intent_id,
        market_id=intent.market_id,
        token_id=intent.token_id,
        side=side,
        status="filled",
        requested_price=intent.price,
        requested_size=intent.size,
        fill_price=fill_price,
        filled_size=intent.size,
        reason=None,
    )


def _validate_intent_against_state(
    intent: OrderIntent, market_state: ExecutableMarketState
) -> None:
    if intent.mode != "paper":
        raise ValueError("only paper intents can be simulated")
    if intent.market_id != market_state.market_id:
        raise ValueError("intent market_id does not match market_state")
    if intent.token_id != market_state.token_id:
        raise ValueError("intent token_id does not match market_state")
    if intent.size != market_state.requested_size:
        raise ValueError("market_state requested_size must match intent size")


def _rejected(intent: OrderIntent, reason: str) -> SimulatedFill:
    return SimulatedFill(
        fill_id=_fill_id(intent, None, f"rejected:{reason}"),
        intent_id=intent.intent_id,
        market_id=intent.market_id,
        token_id=intent.token_id,
        side=intent.side.lower(),
        status="rejected",
        requested_price=intent.price,
        requested_size=intent.size,
        fill_price=None,
        filled_size=0.0,
        reason=reason,
    )


def _fill_id(
    intent: OrderIntent,
    market_state: ExecutableMarketState | None,
    status_key: str,
) -> str:
    observed_at = market_state.observed_at.isoformat() if market_state else ""
    return str(uuid5(NAMESPACE_URL, f"fill:{intent.intent_id}:{observed_at}:{status_key}"))
