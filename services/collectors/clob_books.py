import json
from pathlib import Path
from typing import Any

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_polymarket.clob import (
    ClobClient,
    compute_executable_market_state,
    normalize_clob_book,
)
from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.events import RawEventEnvelope
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.object_store import LocalObjectStore
from hydra_storage.postgres import PostgresConfig, PostgresStore

app = typer.Typer(help="Collect Polymarket CLOB book snapshots.")


def collect_clob_book_state(
    *,
    token_id: str | None = None,
    market_id: str | None = None,
    fixture: Path | None = None,
    requested_size: float = 1.0,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> ExecutableMarketState:
    settings = get_settings()
    store = LocalObjectStore(root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket)
    metadata_store = _metadata_store(metadata_backend)

    if fixture:
        payload = _load_fixture(fixture)
    else:
        if not token_id:
            raise ValueError("token_id is required when no fixture is provided")
        client = ClobClient(
            base_url=settings.clob_base_url,
            timeout_seconds=settings.request_timeout_seconds,
        )
        payload = client.get_book(token_id=token_id)

    raw_event_id: str | None = None
    if write_raw:
        stored_payload = store.put_json(source="polymarket/clob/book", payload=payload)
        envelope = RawEventEnvelope.from_stored_payload(
            source="polymarket.clob.book",
            source_type="book_snapshot",
            source_url=settings.clob_base_url,
            stored_payload=stored_payload,
            metadata={"collector": "clob_books", "token_id": token_id},
        )
        raw_event_id = envelope.event_id
        if metadata_store:
            metadata_store.save_raw_event(envelope)

    snapshot = normalize_clob_book(
        payload,
        token_id=token_id,
        market_id=market_id,
        raw_event_id=raw_event_id,
    )
    state = compute_executable_market_state(snapshot, requested_size=requested_size)

    if isinstance(metadata_store, LocalMetadataStore):
        metadata_store.save_book_snapshot(snapshot)
        metadata_store.save_executable_market_state(state)

    return state


@app.command()
def run(
    token_id: str | None = typer.Option(None, help="CLOB token id to fetch."),
    market_id: str | None = typer.Option(None, help="Optional market id override."),
    fixture: Path | None = typer.Option(None, help="Load a local book fixture instead of CLOB."),
    requested_size: float = typer.Option(1.0, min=0.000001, help="Size for fill-price simulation."),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option(
        "local",
        help="Metadata backend: local, postgres, or none.",
    ),
) -> None:
    configure_logging(get_settings().log_level)
    state = collect_clob_book_state(
        token_id=token_id,
        market_id=market_id,
        fixture=fixture,
        requested_size=requested_size,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    typer.echo(state.model_dump_json())


def main() -> None:
    app()


def _load_fixture(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text())
    if not isinstance(payload, dict):
        raise ValueError("fixture must contain one book object")
    return payload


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
