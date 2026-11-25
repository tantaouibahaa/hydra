import json
from pathlib import Path

from hydra_domains.config import load_domain_config
from hydra_domains.matcher import score_market_for_domain
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_sources.html import parse_html_source_event
from hydra_storage.local_metadata import LocalMetadataStore

from services.jobs.link_domain_sources import link_domain_sources_from_local_metadata


def test_link_domain_sources_from_local_metadata(tmp_path) -> None:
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

    store.save_domain_market_candidate(candidate)
    store.save_source_event(source_event)

    links = link_domain_sources_from_local_metadata(
        domain_id="policy_regulatory_business",
        market_id=market.market_id,
        metadata_dir=tmp_path,
    )

    assert len(links) == 1
    assert links[0].market_id == "policy-market-1"
    assert links[0].source_event_id == source_event.source_event_id
    assert store.list_market_source_links()[0] == links[0]
