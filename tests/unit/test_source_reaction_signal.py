import json
from pathlib import Path

from hydra_contracts.linker import link_source_event_to_markets
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_signals.source_reaction import build_source_reaction_signal
from hydra_sources.html import parse_html_source_event


def test_build_source_reaction_signal_is_review_only() -> None:
    market = normalize_gamma_market(
        json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    )
    source_event = parse_html_source_event(
        html=Path("tests/fixtures/sources/regulator_release.html").read_text(),
        source="example-regulator",
        source_url="https://example.gov/approvals",
    )
    book = normalize_clob_book(
        json.loads(Path("tests/fixtures/polymarket/sample_book.json").read_text())
    )
    market_state = compute_executable_market_state(book, requested_size=50)
    link = link_source_event_to_markets(source_event, [market])[0]

    signal = build_source_reaction_signal(
        source_event=source_event,
        market=market,
        link=link,
        market_state=market_state,
    )

    assert signal.strategy == "source_reaction"
    assert signal.recommended_action == "review"
    assert signal.direction is None
    assert signal.best_bid == 0.44
    assert signal.best_ask == 0.58
    assert signal.uncertainty_reason is not None
