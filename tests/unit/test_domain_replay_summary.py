import json
from pathlib import Path

from hydra_contracts.linker import link_source_event_to_markets
from hydra_domains.config import load_domain_config
from hydra_domains.matcher import score_market_for_domain
from hydra_execution.intents import create_paper_order_intent
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_replay.domain_summary import build_domain_replay_summary
from hydra_signals.source_reaction import build_source_reaction_signal
from hydra_sources.html import parse_html_source_event
from hydra_storage.local_metadata import LocalMetadataStore


def test_build_domain_replay_summary_from_local_metadata(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    config = load_domain_config("policy_regulatory_business")
    market_payloads = json.loads(Path("tests/fixtures/polymarket/domain_markets.json").read_text())
    market = normalize_gamma_market(market_payloads[0])
    candidate = score_market_for_domain(market, config)
    assert candidate is not None

    source_event = parse_html_source_event(
        html=Path("tests/fixtures/sources/regulator_release.html").read_text(),
        source="sec_press_releases",
        source_url="https://www.sec.gov/newsroom/press-releases",
    )
    book = normalize_clob_book(
        json.loads(Path("tests/fixtures/polymarket/sample_book.json").read_text())
    )
    market_state = compute_executable_market_state(book, requested_size=10)
    market_state.market_id = market.market_id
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

    store.save_domain_market_candidate(candidate)
    store.save_canonical_market(market)
    store.save_source_event(source_event)
    store.save_executable_market_state(market_state)
    store.save_market_source_link(link)
    store.save_signal(signal)
    store.save_order_intent(intent)

    summary = build_domain_replay_summary(
        store=store,
        config=config,
        market_id=market.market_id,
    )

    assert summary.domain_id == "policy_regulatory_business"
    assert summary.market_id == "policy-market-1"
    assert summary.domain_score == candidate.score
    assert summary.counts.linked_source_events == 1
    assert summary.counts.book_states == 1
    assert summary.counts.links == 1
    assert summary.counts.signals == 1
    assert summary.counts.paper_decisions == 1
    assert summary.missing == []
