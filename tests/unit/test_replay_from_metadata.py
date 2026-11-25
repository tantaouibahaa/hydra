import json
from pathlib import Path

from hydra_contracts.linker import link_source_event_to_markets
from hydra_execution.intents import create_paper_order_intent
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_replay.timeline import build_replay_window_from_local_metadata
from hydra_signals.source_reaction import build_source_reaction_signal
from hydra_sources.html import parse_html_source_event
from hydra_storage.local_metadata import LocalMetadataStore


def test_build_replay_window_from_local_metadata(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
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
    link = link_source_event_to_markets(source_event, [market])[0]
    signal = build_source_reaction_signal(
        source_event=source_event,
        market=market,
        link=link,
        market_state=market_state,
    )
    intent = create_paper_order_intent(
        signal=signal,
        token_id=book.token_id,
        side="buy",
        price=0.58,
        size=10,
    )

    store.save_canonical_market(market)
    store.save_source_event(source_event)
    store.save_executable_market_state(market_state)
    store.save_market_source_link(link)
    store.save_signal(signal)
    store.save_order_intent(intent)

    replay = build_replay_window_from_local_metadata(store=store, market_id=market.market_id)

    assert replay.market_id == market.market_id
    assert len(replay.source_events) == 1
    assert len(replay.market_states) == 1
    assert len(replay.links) == 1
    assert len(replay.signals) == 1
    assert len(replay.paper_intents) == 1


def test_replay_window_excludes_unlinked_source_events(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    market = normalize_gamma_market(
        json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    )
    unrelated = parse_html_source_event(
        html="<html><title>Unrelated</title><body>Weather report</body></html>",
        source="example-regulator",
        source_url="https://example.gov/weather",
    )
    store.save_canonical_market(market)
    store.save_source_event(unrelated)

    replay = build_replay_window_from_local_metadata(store=store, market_id=market.market_id)

    assert replay.source_events == []


def test_replay_ids_do_not_collide_for_same_artifact_count() -> None:
    from datetime import UTC, datetime

    from hydra_replay.timeline import build_replay_window
    from hydra_schemas.books import ExecutableMarketState

    market = normalize_gamma_market(
        json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    )

    def state(minute: int) -> ExecutableMarketState:
        return ExecutableMarketState(
            token_id="123",
            market_id=market.market_id,
            observed_at=datetime(2026, 6, 1, 12, minute, tzinfo=UTC),
            requested_size=10,
        )

    first = build_replay_window(market=market, market_states=[state(1)])
    second = build_replay_window(market=market, market_states=[state(2)])
    again = build_replay_window(market=market, market_states=[state(1)])

    assert first.replay_id != second.replay_id
    assert first.replay_id == again.replay_id
