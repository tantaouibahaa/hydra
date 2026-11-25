import json
from pathlib import Path
from typing import Any

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_polymarket.data_api import DataApiClient, normalize_trade
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.trades import MarketTrade
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.object_store import LocalObjectStore

app = typer.Typer(help="Collect public Polymarket Data API trades.")


def collect_trades(
    *,
    limit: int = 100,
    offset: int = 0,
    market: str | None = None,
    user: str | None = None,
    side: str | None = None,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> list[MarketTrade]:
    settings = get_settings()
    object_store = LocalObjectStore(
        root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket
    )
    metadata_store = _metadata_store(metadata_backend)

    if fixture:
        payloads = _load_fixture_list(fixture)
    else:
        client = DataApiClient(
            base_url=settings.data_api_base_url,
            timeout_seconds=settings.request_timeout_seconds,
        )
        payloads = client.list_trades(
            limit=limit,
            offset=offset,
            market=market,
            user=user,
            side=side,
        )

    trades: list[MarketTrade] = []
    for payload in payloads[:limit]:
        raw_event_id = None
        if write_raw:
            stored_payload = object_store.put_json(
                source="polymarket/data-api/trades", payload=payload
            )
            envelope = RawEventEnvelope.from_stored_payload(
                source="polymarket.data_api.trades",
                source_type="trade",
                source_url=f"{settings.data_api_base_url}/trades",
                stored_payload=stored_payload,
                metadata={"collector": "trades"},
            )
            raw_event_id = envelope.event_id
            if metadata_store:
                metadata_store.save_raw_event(envelope)

        trade = normalize_trade(payload, raw_event_id=raw_event_id)
        if isinstance(metadata_store, LocalMetadataStore):
            metadata_store.save_trade(trade)
        trades.append(trade)
    return trades


@app.command()
def run(
    limit: int = typer.Option(100, min=1, max=10_000, help="Maximum trades to collect."),
    offset: int = typer.Option(0, min=0, max=10_000, help="Trade offset."),
    market: str | None = typer.Option(None, help="Condition id filter."),
    user: str | None = typer.Option(None, help="User profile wallet filter."),
    side: str | None = typer.Option(None, help="BUY or SELL."),
    fixture: Path | None = typer.Option(None, help="Load trade fixture JSON instead of Data API."),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option("local", help="Metadata backend: local or none."),
) -> None:
    configure_logging(get_settings().log_level)
    trades = collect_trades(
        limit=limit,
        offset=offset,
        market=market,
        user=user,
        side=side,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    for trade in trades:
        typer.echo(trade.model_dump_json())


def main() -> None:
    app()


def _load_fixture_list(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text())
    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    raise ValueError("trade fixture must contain one trade object or a list of trade objects")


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
