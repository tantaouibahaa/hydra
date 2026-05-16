import json
from pathlib import Path

from hydra_polymarket.gamma import normalize_gamma_market
from hydra_schemas.events import RawEventEnvelope, StoredPayload
from hydra_storage.local_metadata import LocalMetadataStore


def test_local_metadata_store_persists_envelope_and_market(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    payload = json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    envelope = RawEventEnvelope.from_stored_payload(
        source="polymarket.gamma.markets",
        source_type="market_metadata",
        source_url="https://gamma-api.polymarket.com",
        stored_payload=StoredPayload(
            object_path="local://hydra-raw/test.json",
            payload_hash="abc123",
            byte_count=10,
        ),
    )
    market = normalize_gamma_market(payload, raw_event_id=envelope.event_id)

    store.save_raw_event(envelope)
    store.save_canonical_market(market)

    raw_events = store.read_jsonl("raw_events.jsonl")
    markets = store.read_jsonl("canonical_markets.jsonl")
    assert raw_events[0]["event_id"] == envelope.event_id
    assert markets[0]["market_id"] == "sample-market-1"
    assert markets[0]["raw_event_id"] == envelope.event_id
