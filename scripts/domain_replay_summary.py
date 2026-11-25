import sys
from pathlib import Path

import typer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_core.config import get_settings  # noqa: E402
from hydra_domains.config import load_domain_config  # noqa: E402
from hydra_replay.domain_summary import build_domain_replay_summary  # noqa: E402
from hydra_storage.local_metadata import LocalMetadataStore  # noqa: E402

app = typer.Typer(help="Summarize domain replay artifacts for one market.")


@app.command()
def run(
    market_id: str = typer.Option(..., help="Canonical market id to summarize."),
    domain: str = typer.Option(
        "policy_regulatory_business",
        help="Domain config id under config/domains.",
    ),
    metadata_dir: Path | None = typer.Option(None, help="Metadata directory override."),
) -> None:
    settings = get_settings()
    config = load_domain_config(domain)
    store = LocalMetadataStore(metadata_dir or settings.data_dir / "metadata")
    summary = build_domain_replay_summary(store=store, config=config, market_id=market_id)
    typer.echo(summary.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
