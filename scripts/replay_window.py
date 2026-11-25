import json
import sys
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_contracts.linker import link_source_event_to_markets  # noqa: E402
from hydra_execution.intents import create_paper_order_intent  # noqa: E402
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book  # noqa: E402
from hydra_polymarket.gamma import normalize_gamma_market  # noqa: E402
from hydra_replay.timeline import build_replay_window  # noqa: E402
from hydra_signals.source_reaction import build_source_reaction_signal  # noqa: E402
from hydra_sources.html import parse_html_source_event  # noqa: E402
from hydra_storage.factory import open_metadata_store  # noqa: E402

app = typer.Typer(help="Build a deterministic replay window from fixtures.")


@app.command()
def run(
    source_fixture: Path = typer.Option(..., help="HTML source fixture."),
    market_fixture: Path = typer.Option(..., help="Gamma market fixture."),
    book_fixture: Path = typer.Option(..., help="CLOB book fixture."),
    source: str = typer.Option("fixture-source", help="Stable source name."),
    side: str = typer.Option("buy", help="Paper side: buy or sell."),
    price: float = typer.Option(0.58, min=0.0, max=1.0, help="Paper limit price."),
    size: float = typer.Option(10.0, min=0.000001, help="Paper order size."),
    metadata_backend: str = typer.Option("local", help="Persist to: local, postgres or none."),
) -> None:
    store = open_metadata_store(metadata_backend)
    source_event = parse_html_source_event(
        html=source_fixture.read_text(),
        source=source,
        source_url=source_fixture.as_posix(),
    )
    market = normalize_gamma_market(json.loads(market_fixture.read_text()))
    book = normalize_clob_book(json.loads(book_fixture.read_text()))
    market_state = compute_executable_market_state(book, requested_size=size)
    links = link_source_event_to_markets(source_event, [market])
    signal = build_source_reaction_signal(
        source_event=source_event,
        market=market,
        link=links[0],
        market_state=market_state,
    )
    paper_intent = create_paper_order_intent(
        signal=signal,
        token_id=book.token_id,
        side=side,
        price=price,
        size=size,
    )
    replay = build_replay_window(
        market=market,
        source_events=[source_event],
        market_states=[market_state],
        links=links,
        signals=[signal],
        paper_intents=[paper_intent],
    )
    store.save_canonical_market(market)
    store.save_source_event(source_event)
    store.save_book_snapshot(book)
    store.save_executable_market_state(market_state)
    for link in links:
        store.save_market_source_link(link)
    store.save_signal(signal)
    store.save_order_intent(paper_intent)
    store.save_replay_window(replay)
    typer.echo(replay.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
