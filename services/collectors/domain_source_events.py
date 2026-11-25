from pathlib import Path

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_domains.config import load_domain_config
from hydra_domains.sources import select_watch_sources, watch_source_id
from hydra_schemas.sources import SourceEvent
from services.collectors.source_events import collect_html_source_event

app = typer.Typer(help="Collect configured authoritative sources for one Hydra domain.")


def collect_domain_source_events(
    *,
    domain_id: str,
    source_id: str | None = None,
    limit: int | None = None,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> list[SourceEvent]:
    config = load_domain_config(domain_id)
    events: list[SourceEvent] = []
    for source in select_watch_sources(config, source_id=source_id, limit=limit):
        if source.source_type != "html":
            raise ValueError(
                f"unsupported source_type for {watch_source_id(source)}: {source.source_type}"
            )
        events.append(
            collect_html_source_event(
                source=watch_source_id(source),
                source_url=source.url,
                fixture=fixture,
                write_raw=write_raw,
                metadata_backend=metadata_backend,
            )
        )
    return events


@app.command()
def run(
    domain: str = typer.Option(
        "policy_regulatory_business",
        help="Domain config id under config/domains.",
    ),
    source: str | None = typer.Option(
        None,
        help="Optional configured source_id to collect.",
    ),
    limit: int | None = typer.Option(
        None,
        min=1,
        help="Maximum configured sources to collect.",
    ),
    fixture: Path | None = typer.Option(
        None,
        help="Use one local HTML fixture for each configured source instead of fetching live URLs.",
    ),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option(
        "local", help="Metadata backend: local, postgres, or none."
    ),
) -> None:
    configure_logging(get_settings().log_level)
    events = collect_domain_source_events(
        domain_id=domain,
        source_id=source,
        limit=limit,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    for event in events:
        typer.echo(event.model_dump_json())


def main() -> None:
    app()


if __name__ == "__main__":
    main()
