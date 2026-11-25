from pathlib import Path

import httpx
import typer
from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.sources import SourceEvent
from hydra_sources.html import parse_html_source_event
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.object_store import LocalObjectStore
from hydra_storage.postgres import PostgresConfig, PostgresStore

app = typer.Typer(help="Collect authoritative source events.")


def collect_html_source_event(
    *,
    source: str,
    source_url: str | None = None,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> SourceEvent:
    settings = get_settings()
    store = LocalObjectStore(root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket)
    metadata_store = _metadata_store(metadata_backend)

    if fixture:
        html = fixture.read_text()
        resolved_url = source_url or fixture.as_posix()
    else:
        if not source_url:
            raise ValueError("source_url is required when no fixture is provided")
        response = httpx.get(source_url, timeout=settings.request_timeout_seconds)
        response.raise_for_status()
        html = response.text
        resolved_url = source_url

    raw_event_id: str | None = None
    payload_hash: str | None = None
    if write_raw:
        stored_payload = store.put_json(
            source=f"sources/{source}/html",
            payload={"url": resolved_url, "html": html},
        )
        payload_hash = stored_payload.payload_hash
        envelope = RawEventEnvelope.from_stored_payload(
            source=source,
            source_type="html_source",
            source_url=resolved_url,
            stored_payload=stored_payload,
            metadata={"collector": "source_events"},
        )
        raw_event_id = envelope.event_id
        if metadata_store:
            metadata_store.save_raw_event(envelope)

    event = parse_html_source_event(
        html=html,
        source=source,
        source_url=resolved_url,
        raw_event_id=raw_event_id,
        payload_hash=payload_hash,
    )
    if isinstance(metadata_store, LocalMetadataStore):
        metadata_store.save_source_event(event)
    return event


@app.command()
def run(
    source: str = typer.Option(..., help="Stable source name, e.g. example-regulator."),
    source_url: str | None = typer.Option(None, help="Source URL to fetch."),
    fixture: Path | None = typer.Option(
        None, help="Load a local HTML fixture instead of fetching."
    ),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option(
        "local",
        help="Metadata backend: local, postgres, or none.",
    ),
) -> None:
    configure_logging(get_settings().log_level)
    event = collect_html_source_event(
        source=source,
        source_url=source_url,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    typer.echo(event.model_dump_json())


def main() -> None:
    app()


def _metadata_store(metadata_backend: str):
    settings = get_settings()
    match metadata_backend:
        case "local":
            return LocalMetadataStore(settings.data_dir / "metadata")
        case "postgres":
            return PostgresStore(PostgresConfig(settings.postgres_dsn))
        case "none":
            return None
        case _:
            raise ValueError("metadata_backend must be one of: local, postgres, none")


if __name__ == "__main__":
    main()
