import json
from pathlib import Path
import sys

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_core.config import get_settings  # noqa: E402
from hydra_replay.performance import summarize_strategy_performance  # noqa: E402
from hydra_storage.local_metadata import LocalMetadataStore  # noqa: E402

app = typer.Typer(help="Build strategy performance summaries from local metadata.")


@app.command()
def run(
    metadata_dir: Path | None = typer.Option(None, help="Metadata directory override."),
    market_id: str | None = typer.Option(None, help="Optional market filter."),
) -> None:
    settings = get_settings()
    store = LocalMetadataStore(metadata_dir or settings.data_dir / "metadata")
    summaries = summarize_strategy_performance(
        signals=store.list_signals(),
        intents=store.list_order_intents(),
        fills=store.list_simulated_fills(),
        attributions=store.list_fill_attributions(),
        market_id=market_id,
    )
    for summary in summaries:
        typer.echo(json.dumps(summary.model_dump(mode="json"), sort_keys=True))


def main() -> None:
    app()


if __name__ == "__main__":
    main()
