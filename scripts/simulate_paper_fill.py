import json
import sys
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_execution.intents import create_paper_order_intent  # noqa: E402
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book  # noqa: E402
from hydra_replay.attribution import attribute_fill_to_mark  # noqa: E402
from hydra_replay.simulator import simulate_order_intent  # noqa: E402
from hydra_schemas.signals import MarketSignal  # noqa: E402
from hydra_storage.factory import open_metadata_store  # noqa: E402

app = typer.Typer(help="Simulate a paper fill and mark-to-market attribution from book fixtures.")


@app.command()
def run(
    entry_book_fixture: Path = typer.Option(..., help="Entry CLOB book fixture."),
    mark_book_fixture: Path = typer.Option(..., help="Mark CLOB book fixture."),
    market_id: str = typer.Option(..., help="Canonical market id."),
    token_id: str = typer.Option(..., help="CLOB token id."),
    side: str = typer.Option(..., help="Paper side: buy or sell."),
    price: float = typer.Option(..., min=0.0, max=1.0, help="Paper limit price."),
    size: float = typer.Option(..., min=0.000001, help="Paper order size."),
    max_slippage_bps: int = typer.Option(0, min=0, help="Allowed simulation slippage."),
    metadata_backend: str = typer.Option("local", help="Persist to: local, postgres or none."),
) -> None:
    store = open_metadata_store(metadata_backend)
    signal = MarketSignal(
        signal_id="manual-simulation",
        strategy="manual",
        market_id=market_id,
    )
    intent = create_paper_order_intent(
        signal=signal,
        token_id=token_id,
        side=side,
        price=price,
        size=size,
        max_slippage_bps=max_slippage_bps,
    )
    entry_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(entry_book_fixture.read_text()), market_id=market_id, token_id=token_id
        ),
        requested_size=size,
    )
    mark_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(mark_book_fixture.read_text()), market_id=market_id, token_id=token_id
        ),
        requested_size=size,
    )
    fill = simulate_order_intent(intent=intent, market_state=entry_state)
    attribution = attribute_fill_to_mark(fill=fill, mark_state=mark_state)
    store.save_signal(signal)
    store.save_order_intent(intent)
    store.save_executable_market_state(entry_state)
    store.save_executable_market_state(mark_state)
    store.save_simulated_fill(fill)
    store.save_fill_attribution(attribution)
    typer.echo(
        json.dumps(
            {
                "intent": intent.model_dump(mode="json"),
                "fill": fill.model_dump(mode="json"),
                "attribution": attribution.model_dump(mode="json"),
            },
            sort_keys=True,
        )
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
