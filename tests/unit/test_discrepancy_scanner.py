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
    assert discrepancies[0].executable is True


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
