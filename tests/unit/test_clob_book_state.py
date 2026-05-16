import json
from pathlib import Path

from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book


def test_compute_executable_market_state_from_book_fixture() -> None:
    payload = json.loads(Path("tests/fixtures/polymarket/sample_book.json").read_text())
    snapshot = normalize_clob_book(payload)

    state = compute_executable_market_state(snapshot, requested_size=50)

    assert state.market_id == "sample-market-1"
    assert state.token_id == "123"
    assert state.best_bid == 0.44
    assert state.best_ask == 0.58
    assert round(state.synthetic_midpoint or 0, 2) == 0.51
    assert round(state.spread or 0, 2) == 0.14
    assert state.display_price_risky is True
    assert state.buy_fill_price == 0.588
    assert state.sell_fill_price == 0.44
    assert state.depth_available_for_buy is True
    assert state.depth_available_for_sell is True


def test_executable_state_marks_missing_depth() -> None:
    payload = json.loads(Path("tests/fixtures/polymarket/sample_book.json").read_text())
    snapshot = normalize_clob_book(payload)

    state = compute_executable_market_state(snapshot, requested_size=10_000)

    assert state.buy_fill_price is None
    assert state.sell_fill_price is None
    assert state.depth_available_for_buy is False
    assert state.depth_available_for_sell is False
