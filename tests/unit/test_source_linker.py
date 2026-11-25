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


def test_resolution_source_domain_boosts_link_and_clears_review() -> None:
    from hydra_contracts.linker import link_source_event_to_markets
    from hydra_schemas.markets import CanonicalMarket
    from hydra_schemas.sources import SourceEvent

    market = CanonicalMarket(
        market_id="fed-dec",
        question="Fed decreases interest rates by 25 bps after December 2026 meeting?",
        rules_text=(
            "Resolves according to the FOMC statement published at "
            "https://www.federalreserve.gov/monetarypolicy.htm"
        ),
    )
    event = SourceEvent(
        source_event_id="fomc-1",
        source="federal_reserve_press_releases",
        source_type="rss_item",
        source_url="https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm",
        title="Federal Reserve issues FOMC statement",
        text="The Committee decided to lower the target range for the federal funds rate.",
    )
    noise = SourceEvent(
        source_event_id="noise",
        source="doj_news",
        source_type="rss_item",
        source_url="https://www.justice.gov/opa/pr/x",
        title="Informal working group meetings are scheduled for December",
        text="Open meetings may be scheduled.",
    )

    links = link_source_event_to_markets(event, [market])

    assert links and links[0].requires_manual_review is False
    assert any("federalreserve.gov" in item for item in links[0].evidence)
    assert link_source_event_to_markets(noise, [market]) == []
