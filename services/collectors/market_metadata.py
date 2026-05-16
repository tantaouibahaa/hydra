import json
from pathlib import Path
from typing import Any

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_polymarket.gamma import GammaClient, normalize_gamma_market
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.markets import CanonicalMarket
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.object_store import LocalObjectStore
from hydra_storage.postgres import PostgresConfig, PostgresStore

app = typer.Typer(help="Collect Polymarket market metadata.")


def collect_gamma_markets(
    *,
    limit: int,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> list[CanonicalMarket]:
    settings = get_settings()
    store = LocalObjectStore(root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket)
    metadata_store = _metadata_store(metadata_backend)

    if fixture:
        payloads = [_load_fixture(fixture)]
    else:
        client = GammaClient(
            base_url=settings.gamma_base_url,
            timeout_seconds=settings.request_timeout_seconds,
        )
        payloads = client.list_markets(limit=limit)

    markets: list[CanonicalMarket] = []
    for payload in payloads[:limit]:
        raw_event_id: str | None = None
        if write_raw:
            stored_payload = store.put_json(source="polymarket/gamma/markets", payload=payload)
            envelope = RawEventEnvelope.from_stored_payload(
                source="polymarket.gamma.markets",
                source_type="market_metadata",
                source_url=settings.gamma_base_url,
                stored_payload=stored_payload,
                metadata={"collector": "market_metadata"},
            )
            raw_event_id = envelope.event_id
            if metadata_store:
                metadata_store.save_raw_event(envelope)

        market = normalize_gamma_market(payload, raw_event_id=raw_event_id)
        if metadata_store:
            metadata_store.save_canonical_market(market)
        markets.append(market)
    return markets


@app.command()
def run(
    limit: int = typer.Option(10, min=1, max=500, help="Maximum markets to collect."),
    fixture: Path | None = typer.Option(None, help="Load a local market fixture instead of Gamma."),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option(
        "local",
        help="Metadata backend: local, postgres, or none.",
    ),
) -> None:
    configure_logging(get_settings().log_level)
    markets = collect_gamma_markets(
        limit=limit,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    for market in markets:
        typer.echo(market.model_dump_json())


def main() -> None:
    app()


def _load_fixture(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text())
    if not isinstance(payload, dict):
        raise ValueError("fixture must contain one market object")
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
