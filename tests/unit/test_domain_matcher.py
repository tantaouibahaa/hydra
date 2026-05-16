import json
from pathlib import Path

from hydra_domains.config import load_domain_config
from hydra_domains.matcher import filter_domain_markets, score_market_for_domain
from hydra_polymarket.gamma import normalize_gamma_market


def test_score_market_for_policy_domain_with_source_evidence() -> None:
    config = load_domain_config("policy_regulatory_business")
    payloads = json.loads(Path("tests/fixtures/polymarket/domain_markets.json").read_text())
    market = normalize_gamma_market(payloads[0])

    candidate = score_market_for_domain(market, config)

    assert candidate is not None
    assert candidate.market_id == "policy-market-1"
    assert "sec" in candidate.matched_keywords
    assert "approval" in candidate.matched_keywords
    assert "sec.gov" in candidate.matched_sources
    assert candidate.score >= 0.2


def test_filter_domain_markets_rejects_excluded_sports_market() -> None:
    config = load_domain_config("policy_regulatory_business")
    payloads = json.loads(Path("tests/fixtures/polymarket/domain_markets.json").read_text())
    markets = [normalize_gamma_market(payload) for payload in payloads]

    candidates = filter_domain_markets(markets, config)

    assert [candidate.market_id for candidate in candidates] == ["policy-market-1"]
