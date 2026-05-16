from pathlib import Path

from services.collectors.holders import collect_holders
from services.collectors.trades import collect_trades


def test_collect_trades_from_fixture_without_metadata() -> None:
    trades = collect_trades(
        fixture=Path("tests/fixtures/polymarket/sample_trade.json"),
        write_raw=False,
        metadata_backend="none",
    )

    assert len(trades) == 1
    assert trades[0].trade_id == "0xabc"


def test_collect_holders_from_fixture_without_metadata() -> None:
    holders = collect_holders(
        fixture=Path("tests/fixtures/polymarket/sample_holders.json"),
        write_raw=False,
        metadata_backend="none",
    )

    assert len(holders) == 1
    assert holders[0].token == "123"
