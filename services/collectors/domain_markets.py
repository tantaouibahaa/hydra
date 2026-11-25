import json
from pathlib import Path
from typing import Any

import typer

from hydra_core.config import get_settings
from hydra_core.logging import configure_logging
from hydra_domains.config import load_domain_config
from hydra_domains.matcher import filter_domain_markets
from hydra_polymarket.gamma import GammaClient, normalize_gamma_market
from hydra_schemas.domains import DomainMarketCandidate
from hydra_schemas.events import RawEventEnvelope
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.object_store import LocalObjectStore

app = typer.Typer(help="Collect Polymarket markets for one Hydra domain.")


def collect_domain_markets(
    *,
    domain_id: str,
    limit: int,
    offset: int = 0,
    min_score: float = 0.2,
    fixture: Path | None = None,
    write_raw: bool = True,
    metadata_backend: str = "local",
) -> list[DomainMarketCandidate]:
    settings = get_settings()
    config = load_domain_config(domain_id)
    raw_store = LocalObjectStore(
        root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket
    )
    metadata_store = _metadata_store(metadata_backend)

    payloads = (
        _load_payloads(fixture) if fixture else _fetch_payloads(config.gamma_tag_ids, limit, offset)
    )
    markets = [normalize_gamma_market(payload) for payload in payloads[:limit]]
    candidates = filter_domain_markets(markets, config, min_score=min_score)

    for candidate in candidates:
        if write_raw:
            stored_payload = raw_store.put_json(
                source=f"polymarket/gamma/domains/{domain_id}",
                payload=candidate.market.raw_payload,
            )
            envelope = RawEventEnvelope.from_stored_payload(
                source="polymarket.gamma.markets",
                source_type="domain_market_metadata",
                source_url=settings.gamma_base_url,
                stored_payload=stored_payload,
                metadata={
                    "collector": "domain_markets",
                    "domain_id": domain_id,
                    "domain_score": candidate.score,
                },
            )
            candidate.market.raw_event_id = envelope.event_id
            if metadata_store:
                metadata_store.save_raw_event(envelope)

        if metadata_store:
            metadata_store.save_canonical_market(candidate.market)
            metadata_store.save_domain_market_candidate(candidate)

    return candidates


@app.command()
def run(
    domain: str = typer.Option(
        "policy_regulatory_business",
        help="Domain config id under config/domains.",
    ),
    limit: int = typer.Option(50, min=1, max=500, help="Maximum markets to inspect."),
    offset: int = typer.Option(0, min=0, help="Gamma market offset for live collection."),
    min_score: float = typer.Option(0.2, min=0.0, max=1.0, help="Minimum domain match score."),
    fixture: Path | None = typer.Option(
        None,
        help="Market fixture JSON (object, list, or {markets: [...]}) instead of Gamma.",
    ),
    no_write_raw: bool = typer.Option(False, help="Skip raw payload persistence."),
    metadata_backend: str = typer.Option("local", help="Metadata backend: local or none."),
) -> None:
    configure_logging(get_settings().log_level)
    candidates = collect_domain_markets(
        domain_id=domain,
        limit=limit,
        offset=offset,
        min_score=min_score,
        fixture=fixture,
        write_raw=not no_write_raw,
        metadata_backend=metadata_backend,
    )
    for candidate in candidates:
        typer.echo(candidate.model_dump_json())


def main() -> None:
    app()


def _fetch_payloads(tag_ids: list[int], limit: int, offset: int) -> list[dict[str, Any]]:
    settings = get_settings()
    client = GammaClient(
        base_url=settings.gamma_base_url,
        timeout_seconds=settings.request_timeout_seconds,
    )
    if not tag_ids:
        return client.list_markets(limit=limit, offset=offset)

    payloads: list[dict[str, Any]] = []
    for tag_id in tag_ids:
        payloads.extend(client.list_markets(limit=limit, offset=offset, tag_id=tag_id))
    return payloads[:limit]


def _load_payloads(path: Path | None) -> list[dict[str, Any]]:
    if path is None:
        raise ValueError("fixture path is required")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return [_ensure_market_payload(item) for item in payload]
    if isinstance(payload, dict) and isinstance(payload.get("markets"), list):
        return [_ensure_market_payload(item) for item in payload["markets"]]
    if isinstance(payload, dict):
        return [payload]
    raise ValueError("fixture must contain a market object, list, or {markets: [...]}")


def _ensure_market_payload(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("market fixture entries must be objects")
    return value


def _metadata_store(metadata_backend: str):
    settings = get_settings()
    match metadata_backend:
        case "local":
            return LocalMetadataStore(settings.data_dir / "metadata")
        case "none":
            return None
        case _:
            raise ValueError("metadata_backend must be one of: local, none")


if __name__ == "__main__":
    main()
