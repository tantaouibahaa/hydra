from pathlib import Path

from services.collectors.clob_books import collect_clob_book_state


def test_collect_clob_book_state_from_fixture_without_metadata() -> None:
    state = collect_clob_book_state(
        fixture=Path("tests/fixtures/polymarket/sample_book.json"),
        requested_size=50,
        write_raw=False,
        metadata_backend="none",
    )

    assert state.market_id == "sample-market-1"
    assert state.token_id == "123"
    assert state.buy_fill_price == 0.588
    assert state.display_price_risky is True
