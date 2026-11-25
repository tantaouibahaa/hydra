from pathlib import Path

import typer

from hydra_contracts.linker import link_source_event_to_markets
from hydra_core.config import get_settings
from hydra_domains.config import load_domain_config
from hydra_domains.sources import configured_source_ids
from hydra_schemas.links import MarketSourceLink
from hydra_storage.local_metadata import LocalMetadataStore

app = typer.Typer(help="Link configured domain source events to domain market candidates.")


def link_domain_sources_from_local_metadata(
    *,
    domain_id: str,
    market_id: str | None = None,
    metadata_dir: Path | None = None,
    min_score: float = 0.12,
) -> list[MarketSourceLink]:
    config = load_domain_config(domain_id)
    root_dir = metadata_dir or get_settings().data_dir / "metadata"
    store = LocalMetadataStore(root_dir)
    source_ids = configured_source_ids(config)

    candidates = [
        candidate
        for candidate in store.list_domain_market_candidates()
        if candidate.domain_id == domain_id
        and (market_id is None or candidate.market_id == market_id)
    ]
    markets = [candidate.market for candidate in candidates]
    source_events = [event for event in store.list_source_events() if event.source in source_ids]

    links: list[MarketSourceLink] = []
    seen: set[tuple[str, str]] = set()
    for source_event in source_events:
        for link in link_source_event_to_markets(
            source_event,
            markets,
            min_score=min_score,
        ):
            key = (link.source_event_id, link.market_id)
            if key in seen:
                continue
            seen.add(key)
            store.save_market_source_link(link)
            links.append(link)

    return links


@app.command()
def run(
    domain: str = typer.Option(
        "policy_regulatory_business",
        help="Domain config id under config/domains.",
    ),
    market_id: str | None = typer.Option(None, help="Optional market id to link."),
    metadata_dir: Path | None = typer.Option(None, help="Metadata directory override."),
    min_score: float = typer.Option(0.12, min=0.0, max=1.0, help="Minimum link score."),
) -> None:
    links = link_domain_sources_from_local_metadata(
        domain_id=domain,
        market_id=market_id,
        metadata_dir=metadata_dir,
        min_score=min_score,
    )
    for link in links:
        typer.echo(link.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
