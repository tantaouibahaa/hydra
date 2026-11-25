from pydantic import BaseModel, Field

from hydra_schemas.books import ExecutableMarketState


class ComplementDiscrepancy(BaseModel):
    market_id: str
    yes_token_id: str
    no_token_id: str
    yes_buy_price: float | None = None
    no_buy_price: float | None = None
    yes_sell_price: float | None = None
    no_sell_price: float | None = None
    buy_sum: float | None = None
    sell_sum: float | None = None
    gross_edge: float
    direction: str
    evidence: list[str] = Field(default_factory=list)
    executable: bool = False


def scan_yes_no_complement(
    *,
    market_id: str,
    yes_state: ExecutableMarketState,
    no_state: ExecutableMarketState,
    min_edge: float = 0.01,
) -> list[ComplementDiscrepancy]:
    discrepancies: list[ComplementDiscrepancy] = []

    if yes_state.buy_fill_price is not None and no_state.buy_fill_price is not None:
        buy_sum = yes_state.buy_fill_price + no_state.buy_fill_price
        edge = 1 - buy_sum
        if edge >= min_edge:
            discrepancies.append(
                ComplementDiscrepancy(
                    market_id=market_id,
                    yes_token_id=yes_state.token_id,
                    no_token_id=no_state.token_id,
                    yes_buy_price=yes_state.buy_fill_price,
                    no_buy_price=no_state.buy_fill_price,
                    buy_sum=buy_sum,
                    gross_edge=edge,
                    direction="buy_yes_and_no",
                    executable=True,
                    evidence=[
                        f"yes buy fill {yes_state.buy_fill_price:.4f}",
                        f"no buy fill {no_state.buy_fill_price:.4f}",
                        f"sum {buy_sum:.4f} below 1.0000",
                    ],
                )
            )

    if yes_state.sell_fill_price is not None and no_state.sell_fill_price is not None:
        sell_sum = yes_state.sell_fill_price + no_state.sell_fill_price
        edge = sell_sum - 1
        if edge >= min_edge:
            discrepancies.append(
                ComplementDiscrepancy(
                    market_id=market_id,
                    yes_token_id=yes_state.token_id,
                    no_token_id=no_state.token_id,
                    yes_sell_price=yes_state.sell_fill_price,
                    no_sell_price=no_state.sell_fill_price,
                    sell_sum=sell_sum,
                    gross_edge=edge,
                    direction="sell_yes_and_no",
                    executable=True,
                    evidence=[
                        f"yes sell fill {yes_state.sell_fill_price:.4f}",
                        f"no sell fill {no_state.sell_fill_price:.4f}",
                        f"sum {sell_sum:.4f} above 1.0000",
                    ],
                )
            )

    return sorted(discrepancies, key=lambda item: item.gross_edge, reverse=True)
