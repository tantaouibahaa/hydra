import json
import sys
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book  # noqa: E402
from hydra_signals.discrepancy import scan_yes_no_complement  # noqa: E402

app = typer.Typer(help="Scan structural discrepancy fixtures.")


@app.command()
def run(
    yes_book_fixture: Path = typer.Option(..., help="Yes token CLOB book fixture."),
    no_book_fixture: Path = typer.Option(..., help="No token CLOB book fixture."),
    market_id: str = typer.Option(..., help="Canonical market id."),
    size: float = typer.Option(1.0, min=0.000001, help="Size for executable fill simulation."),
    min_edge: float = typer.Option(0.01, min=0.0, help="Minimum gross edge."),
) -> None:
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
    )
    for discrepancy in discrepancies:
        typer.echo(discrepancy.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
