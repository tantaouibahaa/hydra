import sys
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_core.config import get_settings  # noqa: E402
from hydra_replay.timeline import build_replay_window_from_local_metadata  # noqa: E402
from hydra_storage.local_metadata import LocalMetadataStore  # noqa: E402

app = typer.Typer(help="Build a replay window from local metadata JSONL files.")


@app.command()
def run(
    market_id: str = typer.Option(..., help="Canonical market id to replay."),
    metadata_dir: Path | None = typer.Option(None, help="Metadata directory override."),
) -> None:
    settings = get_settings()
    store = LocalMetadataStore(metadata_dir or settings.data_dir / "metadata")
    replay = build_replay_window_from_local_metadata(store=store, market_id=market_id)
    typer.echo(replay.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
