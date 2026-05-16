import re
from typing import Any

from hydra_schemas.domains import DomainConfig, DomainMarketCandidate
from hydra_schemas.markets import CanonicalMarket


def score_market_for_domain(
    market: CanonicalMarket,
    config: DomainConfig,
    *,
    min_score: float = 0.2,
) -> DomainMarketCandidate | None:
    text = _market_search_text(market)
    exclude_hits = _matched_terms(text, config.exclude_keywords)
    if exclude_hits:
        return None

    keyword_hits = _matched_terms(text, config.market_keywords)
    source_hits = [domain for domain in config.source_domains if domain.lower() in text]
    if not keyword_hits and not source_hits:
        return None

    weighted_hits = len(keyword_hits) + (2 * len(source_hits))
    denominator = max(5, min(len(config.market_keywords), 20))
    score = min(1.0, weighted_hits / denominator)
    if score < min_score:
        return None

    evidence = [f"keyword:{keyword}" for keyword in keyword_hits]
    evidence.extend(f"source_domain:{domain}" for domain in source_hits)

    return DomainMarketCandidate(
        domain_id=config.domain_id,
        market_id=market.market_id,
        score=round(score, 4),
        matched_keywords=keyword_hits,
        matched_sources=source_hits,
        evidence=evidence,
        market=market,
    )


def filter_domain_markets(
    markets: list[CanonicalMarket],
    config: DomainConfig,
    *,
    min_score: float = 0.2,
) -> list[DomainMarketCandidate]:
    candidates = [
        candidate
        for market in markets
        if (candidate := score_market_for_domain(market, config, min_score=min_score))
    ]
    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)


def _market_search_text(market: CanonicalMarket) -> str:
    parts: list[str] = [
        market.market_id,
        market.slug or "",
        market.question,
        market.description or "",
        market.rules_text or "",
        market.resolution_source or "",
        market.category or "",
        market.group_key or "",
    ]
    parts.extend(_payload_strings(market.raw_payload))
    return " ".join(parts).lower()


def _payload_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (int, float, bool)) or value is None:
        return []
    if isinstance(value, list):
        strings: list[str] = []
        for item in value:
            strings.extend(_payload_strings(item))
        return strings
    if isinstance(value, dict):
        strings = []
        for item in value.values():
            strings.extend(_payload_strings(item))
        return strings
    return []


def _matched_terms(text: str, terms: list[str]) -> list[str]:
    matches: list[str] = []
    for term in terms:
        normalized = term.strip().lower()
        if not normalized:
            continue
        if _contains_term(text, normalized):
            matches.append(term)
    return matches


def _contains_term(text: str, term: str) -> bool:
    escaped = re.escape(term)
    escaped = re.sub(r"\\\s+", r"\\s+", escaped)
    prefix = r"(?<![a-z0-9])" if term[0].isalnum() else ""
    suffix = r"(?![a-z0-9])" if term[-1].isalnum() else ""
    return re.search(f"{prefix}{escaped}{suffix}", text) is not None
