import json
from pathlib import Path

from hydra_contracts.linker import link_source_event_to_markets
from hydra_execution.intents import create_paper_order_intent
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_replay.timeline import build_replay_window
from hydra_signals.source_reaction import build_source_reaction_signal
from hydra_sources.html import parse_html_source_event


def test_build_replay_window_from_fixture_artifacts() -> None:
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
    market_state = compute_executable_market_state(book, requested_size=10)
    links = link_source_event_to_markets(source_event, [market])
    signal = build_source_reaction_signal(
        source_event=source_event,
        market=market,
        link=links[0],
        market_state=market_state,
    )
    intent = create_paper_order_intent(
        signal=signal,
        token_id=book.token_id,
        side="buy",
        price=0.58,
        size=10,
    )

    replay = build_replay_window(
        market=market,
        source_events=[source_event],
        market_states=[market_state],
        links=links,
        signals=[signal],
        paper_intents=[intent],
    )

    assert replay.market_id == "sample-market-1"
    assert replay.opened_at is not None
    assert replay.closed_at is not None
    assert len(replay.source_events) == 1
    assert len(replay.market_states) == 1
    assert len(replay.signals) == 1
    assert len(replay.paper_intents) == 1
