import json
from pathlib import Path
from typing import Any

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_polymarket.data_api import DataApiClient, normalize_holders_response
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.trades import HolderPosition
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.object_store import LocalObjectStore

app = typer.Typer(help="Collect public Polymarket Data API holders.")


def collect_holders(
    *,
    market: str | None = None,
    limit: int = 20,
    min_balance: int = 1,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> list[HolderPosition]:
    settings = get_settings()
    object_store = LocalObjectStore(
        root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket
    )
    metadata_store = _metadata_store(metadata_backend)

    if fixture:
        payloads = _load_fixture_list(fixture)
    else:
        if not market:
            raise ValueError("market condition id is required when no fixture is provided")
        client = DataApiClient(
            base_url=settings.data_api_base_url,
            timeout_seconds=settings.request_timeout_seconds,
        )
        payloads = client.list_holders(market=market, limit=limit, min_balance=min_balance)

    holders: list[HolderPosition] = []
    for payload in payloads:
        raw_event_id = None
        if write_raw:
            stored_payload = object_store.put_json(
                source="polymarket/data-api/holders", payload=payload
            )
            envelope = RawEventEnvelope.from_stored_payload(
                source="polymarket.data_api.holders",
                source_type="holders",
                source_url=f"{settings.data_api_base_url}/holders",
                stored_payload=stored_payload,
                metadata={"collector": "holders", "market": market},
            )
            raw_event_id = envelope.event_id
            if metadata_store:
                metadata_store.save_raw_event(envelope)

        normalized = normalize_holders_response(payload, raw_event_id=raw_event_id)
        if isinstance(metadata_store, LocalMetadataStore):
            for holder in normalized:
                metadata_store.save_holder_position(holder)
        holders.extend(normalized)
    return holders


@app.command()
def run(
    market: str | None = typer.Option(None, help="Condition id filter. Required without fixture."),
    limit: int = typer.Option(20, min=1, max=20, help="Maximum holders per token."),
    min_balance: int = typer.Option(1, min=0, max=999999, help="Minimum balance."),
    fixture: Path | None = typer.Option(None, help="Load holder fixture JSON instead of Data API."),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option("local", help="Metadata backend: local or none."),
) -> None:
    configure_logging(get_settings().log_level)
    holders = collect_holders(
        market=market,
        limit=limit,
        min_balance=min_balance,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    for holder in holders:
        typer.echo(holder.model_dump_json())


def main() -> None:
    app()


def _load_fixture_list(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text())
    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    raise ValueError("holder fixture must contain one holders object or a list")


def _metadata_store(metadata_backend: str):
    match metadata_backend:
        case "local":
            return LocalMetadataStore(get_settings().data_dir / "metadata")
        case "none":
            return None
        case _:
            raise ValueError("metadata_backend must be one of: local, none")


if __name__ == "__main__":
    main()
