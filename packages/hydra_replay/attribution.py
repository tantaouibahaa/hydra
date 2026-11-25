from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.execution import FillAttribution, SimulatedFill


def attribute_fill_to_mark(
    *,
    fill: SimulatedFill,
    mark_state: ExecutableMarketState,
) -> FillAttribution:
    if fill.status != "filled" or fill.fill_price is None or fill.filled_size <= 0:
        return FillAttribution(
            fill_id=fill.fill_id,
            intent_id=fill.intent_id,
            market_id=fill.market_id,
            token_id=fill.token_id,
            side=fill.side,
            status=fill.status,
            entry_price=fill.fill_price,
            mark_price=None,
            filled_size=fill.filled_size,
            mark_to_market_pnl=None,
            basis="unfilled",
        )

    if fill.token_id != mark_state.token_id:
        raise ValueError("fill token_id does not match mark_state")

    side = fill.side.lower()
    if side == "buy":
        mark_price = mark_state.sell_fill_price
        basis = "exit_at_size_adjusted_bid"
        pnl = None if mark_price is None else (mark_price - fill.fill_price) * fill.filled_size
    elif side == "sell":
        mark_price = mark_state.buy_fill_price
        basis = "exit_at_size_adjusted_ask"
        pnl = None if mark_price is None else (fill.fill_price - mark_price) * fill.filled_size
    else:
        raise ValueError("fill side must be buy or sell")

    return FillAttribution(
        fill_id=fill.fill_id,
        intent_id=fill.intent_id,
        market_id=fill.market_id,
        token_id=fill.token_id,
        side=side,
        status=fill.status,
        entry_price=fill.fill_price,
        mark_price=mark_price,
        filled_size=fill.filled_size,
        mark_to_market_pnl=pnl,
        net_pnl=pnl,
        basis=basis,
    )
