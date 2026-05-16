import json
from pathlib import Path

from hydra_polymarket.data_api import normalize_holders_response, normalize_trade


def test_normalize_trade_from_fixture() -> None:
    payload = json.loads(Path("tests/fixtures/polymarket/sample_trade.json").read_text())

    trade = normalize_trade(payload, raw_event_id="raw-1")

    assert trade.raw_event_id == "raw-1"
    assert trade.trade_id == "0xabc"
    assert trade.side == "BUY"
    assert trade.asset == "123"
    assert trade.condition_id.startswith("0x")
    assert trade.price == 0.58
    assert trade.size == 25
    assert trade.observed_at is not None


def test_normalize_holders_response_from_fixture() -> None:
    payload = json.loads(Path("tests/fixtures/polymarket/sample_holders.json").read_text())

    holders = normalize_holders_response(payload, raw_event_id="raw-1")

    assert len(holders) == 1
    assert holders[0].token == "123"
    assert holders[0].raw_event_id == "raw-1"
    assert holders[0].amount == 25
