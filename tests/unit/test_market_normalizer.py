import json
from pathlib import Path

from hydra_polymarket.gamma import normalize_gamma_market


def test_normalize_gamma_market_from_fixture() -> None:
    payload = json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())

    market = normalize_gamma_market(payload, raw_event_id="raw-1")

    assert market.market_id == "sample-market-1"
    assert market.raw_event_id == "raw-1"
    assert market.polymarket_event_id == "sample-event-1"
    assert market.condition_id == "0xcondition"
    assert market.token_ids == ["123", "456"]
    assert market.category == "policy"
    assert market.active is True
    assert market.closed is False
    assert market.negative_risk is False
    assert market.end_time is not None

