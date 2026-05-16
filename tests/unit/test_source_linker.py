import json
from pathlib import Path

from hydra_contracts.linker import link_source_event_to_markets
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_sources.html import parse_html_source_event


def test_link_source_event_to_market_fixture() -> None:
    market_payload = json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    market = normalize_gamma_market(market_payload)
    source_event = parse_html_source_event(
        html=Path("tests/fixtures/sources/regulator_release.html").read_text(),
        source="example-regulator",
        source_url="https://example.gov/approvals",
    )

    links = link_source_event_to_markets(source_event, [market])

    assert len(links) == 1
    assert links[0].market_id == "sample-market-1"
    assert "regulator" in links[0].matched_terms
    assert links[0].score > 0
