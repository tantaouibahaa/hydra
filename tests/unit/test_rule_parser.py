import json
from pathlib import Path

from hydra_contracts.parser import parse_market_rules
from hydra_polymarket.gamma import normalize_gamma_market
from hydra_schemas.markets import CanonicalMarket


def test_parse_market_rules_extracts_primary_source() -> None:
    payload = json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    market = normalize_gamma_market(payload)

    parsed = parse_market_rules(market)

    assert parsed.primary_source == "https://example.gov/approvals"
    assert parsed.resolution_deadline is not None
    assert parsed.source_confidence >= 0.75
    assert parsed.requires_manual_review is False
    assert parsed.allowed_edge_cases
    assert parsed.excluded_edge_cases


def test_parse_market_rules_flags_missing_source() -> None:
    market = CanonicalMarket(
        market_id="ambiguous-1",
        question="Will something happen?",
        description="This market will resolve based on available reporting.",
    )

    parsed = parse_market_rules(market)

    assert parsed.requires_manual_review is True
    assert "missing_primary_source" in parsed.ambiguity_flags
