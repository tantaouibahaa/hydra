from datetime import UTC, datetime

from hydra_core.http import default_headers
from hydra_polymarket.clob import normalize_clob_book, parse_timestamp


def test_live_book_epoch_millisecond_timestamp_is_parsed() -> None:
    # Shape captured from a live https://clob.polymarket.com/book response.
    payload = {
        "market": "0xb9ae",
        "asset_id": "176405",
        "timestamp": "1795633445269",
        "bids": [{"price": "0.001", "size": "32414"}],
        "asks": [{"price": "0.999", "size": "100"}],
    }

    snapshot = normalize_clob_book(payload)

    assert snapshot.observed_at == datetime(2026, 11, 25, 19, 4, 5, 269000, tzinfo=UTC)
    assert snapshot.token_id == "176405"
    assert snapshot.market_id == "0xb9ae"


def test_parse_timestamp_variants() -> None:
    assert parse_timestamp(1_700_000_000) == datetime.fromtimestamp(1_700_000_000, tz=UTC)
    assert parse_timestamp("1700000000000") == datetime.fromtimestamp(1_700_000_000, tz=UTC)
    assert parse_timestamp("2026-06-01T12:00:00Z") == datetime(2026, 6, 1, 12, tzinfo=UTC)
    assert parse_timestamp("2026-06-01T12:00:00").tzinfo is UTC
    assert parse_timestamp("not-a-time") is None
    assert parse_timestamp(None) is None


def test_outbound_requests_carry_a_contactable_user_agent() -> None:
    user_agent = default_headers()["User-Agent"]

    assert not user_agent.startswith("python-httpx")
    assert "@" in user_agent
