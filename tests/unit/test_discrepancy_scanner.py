import json
from pathlib import Path

from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book
from hydra_signals.discrepancy import scan_yes_no_complement


def test_scan_yes_no_complement_finds_buy_sum_below_one() -> None:
    yes_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_yes_book.json").read_text())
        ),
        requested_size=10,
    )
    no_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_no_book.json").read_text())
        ),
        requested_size=10,
    )

    discrepancies = scan_yes_no_complement(
        market_id="sample-market-1",
        yes_state=yes_state,
        no_state=no_state,
        min_edge=0.01,
    )

    assert len(discrepancies) == 1
    assert discrepancies[0].direction == "buy_yes_and_no"
    assert round(discrepancies[0].gross_edge, 2) == 0.02
    # 0.05 taker fee curve: 0.05 * (0.48 * 0.52 + 0.50 * 0.50) = 0.02498 per unit.
    assert round(discrepancies[0].fees_per_unit, 5) == 0.02498
    assert discrepancies[0].net_edge < 0
    assert discrepancies[0].executable is False


def test_scan_yes_no_complement_is_executable_on_fee_free_markets() -> None:
    yes_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_yes_book.json").read_text())
        ),
        requested_size=10,
    )
    no_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_no_book.json").read_text())
        ),
        requested_size=10,
    )

    discrepancies = scan_yes_no_complement(
        market_id="sample-market-1",
        yes_state=yes_state,
        no_state=no_state,
        min_edge=0.01,
        fee_rate=0.0,
    )

    assert discrepancies[0].executable is True
    assert round(discrepancies[0].net_edge, 2) == 0.02


def test_scan_yes_no_complement_respects_min_edge() -> None:
    yes_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_yes_book.json").read_text())
        ),
        requested_size=10,
    )
    no_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_no_book.json").read_text())
        ),
        requested_size=10,
    )

    discrepancies = scan_yes_no_complement(
        market_id="sample-market-1",
        yes_state=yes_state,
        no_state=no_state,
        min_edge=0.05,
    )

    assert discrepancies == []
