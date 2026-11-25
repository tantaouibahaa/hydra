import logging
from pathlib import Path

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_domains.config import load_domain_config
from hydra_domains.sources import select_watch_sources, watch_source_id
from hydra_schemas.sources import SourceEvent
from hydra_storage.factory import open_metadata_store, open_object_store
from hydra_storage.metadata import MetadataStore
from services.collectors.source_items import collect_watch_source

app = typer.Typer(help="Collect configured authoritative sources for one Hydra domain.")
logger = logging.getLogger(__name__)


def collect_domain_source_events(
    *,
    domain_id: str,
    source_id: str | None = None,
    limit: int | None = None,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
    metadata_store: MetadataStore | None = None,
    fetch_item_pages: int = 0,
    raise_errors: bool = True,
) -> list[SourceEvent]:
    """Collect every configured source for a domain; returns only newly seen items."""
    config = load_domain_config(domain_id)
    store = metadata_store or open_metadata_store(metadata_backend)
    raw_store = open_object_store() if write_raw else None
    known_ids = {event.source_event_id for event in store.list_source_events()}
    events: list[SourceEvent] = []
    for source in select_watch_sources(config, source_id=source_id, limit=limit):
        try:
            events.extend(
                collect_watch_source(
                    source,
                    metadata_store=store,
                    raw_store=raw_store,
                    fixture=fixture,
                    write_raw=write_raw,
                    fetch_item_pages=fetch_item_pages,
                    known_ids=known_ids,
                )
            )
        except Exception as exc:
            if raise_errors:
                raise
            logger.warning("source %s failed: %s", watch_source_id(source), exc)
    return events


@app.command()
def run(
    domain: str = typer.Option(
        "policy_regulatory_business",
        help="Domain config id under config/domains.",
    ),
    source: str | None = typer.Option(None, help="Optional configured source_id to collect."),
    limit: int | None = typer.Option(None, min=1, help="Maximum configured sources to collect."),
    fixture: Path | None = typer.Option(
        None,
        help="Use one local index/feed fixture for each configured source instead of fetching.",
    ),
    fetch_item_pages: int = typer.Option(0, min=0, help="Fetch up to N new html item pages."),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option("local", help="local, postgres, or none."),
) -> None:
    configure_logging(get_settings().log_level)
    events = collect_domain_source_events(
        domain_id=domain,
        source_id=source,
        limit=limit,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
        fetch_item_pages=fetch_item_pages,
    )
    for event in events:
        typer.echo(event.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
