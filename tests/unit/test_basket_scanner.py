import json
from datetime import UTC, datetime
from pathlib import Path

from hydra_polymarket.gamma import normalize_gamma_event
from hydra_schemas.books import BookLevel, OrderBookSnapshot
from hydra_signals.baskets import scan_binary_complement, scan_neg_risk_event, walk_book

NOW = datetime(2026, 11, 25, 19, 0, tzinfo=UTC)
EVENT = normalize_gamma_event(
    json.loads(Path("tests/fixtures/polymarket/neg_risk_event.json").read_text())
)


def _book(token_id: str, bid: float, ask: float, size: float = 1000) -> OrderBookSnapshot:
    return OrderBookSnapshot(
        token_id=token_id,
        observed_at=NOW,
        bids=[BookLevel(price=bid, size=size)],
        asks=[BookLevel(price=ask, size=size), BookLevel(price=min(ask + 0.05, 1), size=size)],
    )


def _books(yes_asks: list[float], spread: float = 0.01, size: float = 1000) -> dict:
    books = {}
    for market, ask in zip(EVENT.markets, yes_asks, strict=True):
        books[market.yes_token_id] = _book(market.yes_token_id, ask - spread, ask, size)
        # Mirrored NO book, as the CLOB presents it.
        books[market.no_token_id] = _book(market.no_token_id, 1 - ask, 1 - ask + spread, size)
    return books


def test_event_normalisation_from_live_gamma_payload() -> None:
    assert EVENT.neg_risk is True
    assert len(EVENT.markets) == 5
    market = EVENT.markets[0]
    assert market.outcomes == ["Yes", "No"]
    assert market.yes_token_id == market.token_ids[0]
    assert market.tradable is True
    assert "Fed" in EVENT.tags


def test_fairly_priced_event_has_no_discrepancy_but_records_a_quote() -> None:
    found, quote = scan_neg_risk_event(EVENT, _books([0.01, 0.01, 0.05, 0.93, 0.02]), now=NOW)

    assert found == []
    assert round(quote.sum_yes_ask, 4) == 1.02
    assert round(quote.yes_basket_edge, 4) == -0.02
    assert quote.priced_legs == 5


def test_yes_basket_below_one_is_found_and_fee_adjusted() -> None:
    found, quote = scan_neg_risk_event(EVENT, _books([0.01, 0.01, 0.04, 0.90, 0.02]), now=NOW)

    yes = next(item for item in found if item.kind == "neg_risk_yes_basket")
    assert round(yes.gross_edge, 4) == 0.02
    assert yes.fees_total > 0
    assert yes.net_edge < yes.gross_edge
    assert yes.executable is True
    assert yes.size == 1000  # depth-capped at the best level's size
    assert len(yes.legs) == 5


def test_edge_eaten_by_fees_is_not_executable() -> None:
    # Gross edge of 0.001 per basket cannot pay the taker fee on five legs.
    found, _ = scan_neg_risk_event(EVENT, _books([0.01, 0.01, 0.049, 0.90, 0.03]), now=NOW)

    yes = next(item for item in found if item.kind == "neg_risk_yes_basket")
    assert yes.gross_edge > 0
    assert yes.net_edge < 0
    assert yes.executable is False


def test_no_basket_and_sell_yes_are_detected() -> None:
    books = _books([0.03, 0.03, 0.08, 0.95, 0.04], spread=0.001)
    found, quote = scan_neg_risk_event(EVENT, books, now=NOW)
    kinds = {item.kind: item for item in found}

    assert "neg_risk_sell_yes" in kinds
    assert kinds["neg_risk_sell_yes"].executable is False
    assert "requires_yes_inventory" in kinds["neg_risk_sell_yes"].rule_risk_flags
    assert "neg_risk_no_basket" in kinds
    assert kinds["neg_risk_no_basket"].payout == 4
    assert quote.no_basket_edge > 0


def test_missing_books_are_flagged_and_block_execution() -> None:
    books = _books([0.01, 0.01, 0.04, 0.90, 0.02])
    books.pop(EVENT.markets[0].no_token_id)

    found, quote = scan_neg_risk_event(EVENT, books, now=NOW)

    assert "missing_books" in quote.rule_risk_flags
    assert all(not item.executable for item in found)


def test_walk_book_partial_depth() -> None:
    levels = [BookLevel(price=0.4, size=10), BookLevel(price=0.5, size=10)]
    assert walk_book(levels, 15) == (0.4 * 10 + 0.5 * 5) / 15
    assert walk_book(levels, 25) is None


def test_binary_complement_on_mirrored_books_is_clean() -> None:
    market = EVENT.markets[3]
    books = _books([0.01, 0.01, 0.05, 0.93, 0.02])

    assert scan_binary_complement(market, books, now=NOW) == []


def test_augmented_outcome_sets_are_never_riskless() -> None:
    augmented = EVENT.model_copy(update={"neg_risk_augmented": True})

    found, quote = scan_neg_risk_event(augmented, _books([0.01, 0.01, 0.04, 0.90, 0.02]), now=NOW)

    assert "augmented_outcome_set" in quote.rule_risk_flags
    assert found and all(not item.executable for item in found)
