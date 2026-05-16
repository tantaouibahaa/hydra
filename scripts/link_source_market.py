import json
from pathlib import Path
import sys

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_contracts.linker import link_source_event_to_markets  # noqa: E402
from hydra_polymarket.gamma import normalize_gamma_market  # noqa: E402
from hydra_sources.html import parse_html_source_event  # noqa: E402

app = typer.Typer(help="Link a source fixture to market fixtures.")


@app.command()
def run(
    source_fixture: Path = typer.Option(..., help="HTML source fixture."),
    market_fixture: Path = typer.Option(..., help="Gamma market fixture."),
    source: str = typer.Option("fixture-source", help="Stable source name."),
) -> None:
    source_event = parse_html_source_event(
        html=source_fixture.read_text(),
        source=source,
        source_url=source_fixture.as_posix(),
    )
    market_payload = json.loads(market_fixture.read_text())
    market = normalize_gamma_market(market_payload)
    links = link_source_event_to_markets(source_event, [market])
    for link in links:
        typer.echo(link.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
