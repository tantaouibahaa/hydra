from pydantic import BaseModel, Field

from hydra_risk.fees import CONSERVATIVE_FEE_RATE, taker_fee
from hydra_schemas.books import ExecutableMarketState


class ComplementDiscrepancy(BaseModel):
    market_id: str
    yes_token_id: str
    no_token_id: str
    size: float
    yes_buy_price: float | None = None
    no_buy_price: float | None = None
    yes_sell_price: float | None = None
    no_sell_price: float | None = None
    buy_sum: float | None = None
    sell_sum: float | None = None
    gross_edge: float
    fees_per_unit: float = 0.0
    net_edge: float
    direction: str
    evidence: list[str] = Field(default_factory=list)
    executable: bool = False


def scan_yes_no_complement(
    *,
    market_id: str,
    yes_state: ExecutableMarketState,
    no_state: ExecutableMarketState,
    min_edge: float = 0.01,
    fee_rate: float = CONSERVATIVE_FEE_RATE,
) -> list[ComplementDiscrepancy]:
    """Yes/No complement check at size-adjusted fill prices, net of taker fees.

    A discrepancy is reported when the gross edge clears ``min_edge``; it is only marked
    executable when the edge after the fee curve still clears ``min_edge``.
    """
    size = yes_state.requested_size
    discrepancies: list[ComplementDiscrepancy] = []

    def fees_per_unit(*prices: float) -> float:
        return sum(taker_fee(price, size, fee_rate) for price in prices) / size

    if yes_state.buy_fill_price is not None and no_state.buy_fill_price is not None:
        buy_sum = yes_state.buy_fill_price + no_state.buy_fill_price
        edge = 1 - buy_sum
        if edge >= min_edge:
            fees = fees_per_unit(yes_state.buy_fill_price, no_state.buy_fill_price)
            discrepancies.append(
                ComplementDiscrepancy(
                    market_id=market_id,
                    yes_token_id=yes_state.token_id,
                    no_token_id=no_state.token_id,
                    size=size,
                    yes_buy_price=yes_state.buy_fill_price,
                    no_buy_price=no_state.buy_fill_price,
                    buy_sum=buy_sum,
                    gross_edge=edge,
                    fees_per_unit=fees,
                    net_edge=edge - fees,
                    direction="buy_yes_and_no",
                    executable=edge - fees >= min_edge,
                    evidence=[
                        f"yes buy fill {yes_state.buy_fill_price:.4f}",
                        f"no buy fill {no_state.buy_fill_price:.4f}",
                        f"sum {buy_sum:.4f} below 1.0000",
                        f"taker fees {fees:.4f}/unit at rate {fee_rate}",
                    ],
                )
            )

    if yes_state.sell_fill_price is not None and no_state.sell_fill_price is not None:
        sell_sum = yes_state.sell_fill_price + no_state.sell_fill_price
        edge = sell_sum - 1
        if edge >= min_edge:
            fees = fees_per_unit(yes_state.sell_fill_price, no_state.sell_fill_price)
            discrepancies.append(
                ComplementDiscrepancy(
                    market_id=market_id,
                    yes_token_id=yes_state.token_id,
                    no_token_id=no_state.token_id,
                    size=size,
                    yes_sell_price=yes_state.sell_fill_price,
                    no_sell_price=no_state.sell_fill_price,
                    sell_sum=sell_sum,
                    gross_edge=edge,
                    fees_per_unit=fees,
                    net_edge=edge - fees,
                    direction="sell_yes_and_no",
                    # Selling both sides needs inventory in both tokens; never executable flat.
                    executable=False,
                    evidence=[
                        f"yes sell fill {yes_state.sell_fill_price:.4f}",
                        f"no sell fill {no_state.sell_fill_price:.4f}",
                        f"sum {sell_sum:.4f} above 1.0000",
                        "requires existing yes and no inventory",
                    ],
                )
            )

    return sorted(discrepancies, key=lambda item: item.net_edge, reverse=True)
