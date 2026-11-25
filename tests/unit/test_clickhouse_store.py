from datetime import UTC, datetime

import pytest

from hydra_schemas.books import ExecutableMarketState
from hydra_storage.clickhouse import (
    ClickHouseConfig,
    ClickHouseStore,
    _clickhouse_datetime64,
    _split_statements,
)


def test_split_clickhouse_migration_statements() -> None:
    statements = _split_statements("CREATE DATABASE x; CREATE TABLE y (id String);")

    assert statements == ["CREATE DATABASE x", "CREATE TABLE y (id String)"]


def test_clickhouse_datetime64_format() -> None:
    value = datetime(2026, 6, 1, 12, 0, 0, 123456, tzinfo=UTC)

    assert _clickhouse_datetime64(value) == "2026-06-01 12:00:00.123"


def test_insert_executable_market_states_formats_json_each_row(monkeypatch) -> None:
    calls = []

    class Response:
        def raise_for_status(self) -> None:
            return None

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return Response()

    monkeypatch.setattr("hydra_storage.clickhouse.httpx.post", fake_post)
    store = ClickHouseStore(ClickHouseConfig("http://hydra:hydra@localhost:8123"))
    state = ExecutableMarketState(
        market_id="sample-market-1",
        token_id="123",
        observed_at=datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC),
        best_bid=0.44,
        best_ask=0.58,
        synthetic_midpoint=0.51,
        spread=0.14,
        buy_fill_price=0.588,
        sell_fill_price=0.44,
        requested_size=50,
        display_price_risky=True,
        depth_available_for_buy=True,
        depth_available_for_sell=True,
    )

    store.insert_executable_market_states([state])

    assert calls[0]["url"] == "http://hydra:hydra@localhost:8123"
    assert (
        calls[0]["params"]["query"]
        == "INSERT INTO hydra.executable_market_states FORMAT JSONEachRow"
    )
    assert '"observed_at": "2026-06-01 12:00:00.000"' in calls[0]["content"]


def test_invalid_clickhouse_table_names_are_rejected() -> None:
    store = ClickHouseStore(ClickHouseConfig("http://localhost:8123"))

    with pytest.raises(ValueError):
        store.count_rows("hydra.trades; DROP TABLE hydra.trades")
