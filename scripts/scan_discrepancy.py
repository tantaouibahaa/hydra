import json
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book  # noqa: E402
from hydra_schemas.discrepancies import Discrepancy, DiscrepancyLeg  # noqa: E402
from hydra_signals.discrepancy import ComplementDiscrepancy, scan_yes_no_complement  # noqa: E402
from hydra_storage.factory import open_metadata_store  # noqa: E402

app = typer.Typer(help="Scan structural discrepancy fixtures.")


@app.command()
def run(
    yes_book_fixture: Path = typer.Option(..., help="Yes token CLOB book fixture."),
    no_book_fixture: Path = typer.Option(..., help="No token CLOB book fixture."),
    market_id: str = typer.Option(..., help="Canonical market id."),
    size: float = typer.Option(1.0, min=0.000001, help="Size for executable fill simulation."),
    min_edge: float = typer.Option(0.01, min=0.0, help="Minimum gross edge."),
    fee_rate: float = typer.Option(0.05, min=0.0, help="Taker fee rate (feeSchedule.rate)."),
    metadata_backend: str = typer.Option("local", help="Persist to: local, postgres or none."),
) -> None:
    store = open_metadata_store(metadata_backend)
    yes_snapshot = normalize_clob_book(
        json.loads(yes_book_fixture.read_text()), market_id=market_id
    )
    no_snapshot = normalize_clob_book(json.loads(no_book_fixture.read_text()), market_id=market_id)
    yes_state = compute_executable_market_state(yes_snapshot, requested_size=size)
    no_state = compute_executable_market_state(no_snapshot, requested_size=size)
    discrepancies = scan_yes_no_complement(
        market_id=market_id,
        yes_state=yes_state,
        no_state=no_state,
        min_edge=min_edge,
        fee_rate=fee_rate,
    )
    for discrepancy in discrepancies:
        store.save_discrepancy(to_discrepancy(discrepancy))
        typer.echo(discrepancy.model_dump_json())


def to_discrepancy(item: ComplementDiscrepancy) -> Discrepancy:
    buying = item.direction == "buy_yes_and_no"
    prices = (
        (item.yes_buy_price, item.no_buy_price)
        if buying
        else (item.yes_sell_price, item.no_sell_price)
    )
    side = "buy" if buying else "sell"
    return Discrepancy(
        discrepancy_id=str(
            uuid5(NAMESPACE_URL, f"complement:{item.market_id}:{item.direction}:{prices}")
        ),
        kind="binary_complement" if buying else "binary_complement_sell",
        market_ids=[item.market_id],
        legs=[
            DiscrepancyLeg(
                market_id=item.market_id,
                token_id=token,
                outcome=outcome,
                side=side,
                fill_price=price,
            )
            for token, outcome, price in (
                (item.yes_token_id, "Yes", prices[0]),
                (item.no_token_id, "No", prices[1]),
            )
        ],
        size=item.size,
        payout=1.0,
        gross_edge=item.gross_edge,
        fees_total=item.fees_per_unit * item.size,
        net_edge=item.net_edge,
        net_profit=item.net_edge * item.size,
        executable=item.executable,
        evidence=item.evidence,
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
