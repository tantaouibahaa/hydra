import re

from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.sources import SourceEvent

STOPWORDS = {
    "about",
    "after",
    "and",
    "available",
    "based",
    "before",
    "between",
    "count",
    "deadline",
    "from",
    "market",
    "notice",
    "official",
    "page",
    "product",
    "publish",
    "publishes",
    "reporting",
    "resolve",
    "resolved",
    "resolution",
    "this",
    "the",
    "will",
    "with",
}


def link_source_event_to_markets(
    source_event: SourceEvent,
    markets: list[CanonicalMarket],
    *,
    min_score: float = 0.12,
) -> list[MarketSourceLink]:
    links: list[MarketSourceLink] = []
    source_terms = _terms(
        " ".join(
            part
            for part in (
                source_event.title,
                source_event.text,
                " ".join(source_event.extracted_entities),
            )
            if part
        )
    )

    for market in markets:
        market_text = " ".join(
            part
            for part in (
                market.question,
                market.description,
                market.rules_text,
                market.resolution_source,
            )
            if part
        )
        market_terms = _terms(market_text)
        matched_terms = sorted(source_terms & market_terms)
        if not matched_terms:
            continue

        score = min(len(matched_terms) / max(len(market_terms), 1), 1.0)
        if score < min_score:
            continue

        links.append(
            MarketSourceLink(
                source_event_id=source_event.source_event_id,
                market_id=market.market_id,
                score=score,
                matched_terms=matched_terms,
                evidence=_evidence(source_event, market, matched_terms),
                requires_manual_review=score < 0.30,
            )
        )

    return sorted(links, key=lambda link: link.score, reverse=True)


def _terms(text: str) -> set[str]:
    terms = set()
    for raw in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", text.lower()):
        token = raw.strip("-")
        if token and token not in STOPWORDS:
            terms.add(token)
    return terms


def _evidence(
    source_event: SourceEvent, market: CanonicalMarket, matched_terms: list[str]
) -> list[str]:
    evidence = [f"matched terms: {', '.join(matched_terms[:12])}"]
    if source_event.title:
        evidence.append(f"source title: {source_event.title}")
    evidence.append(f"market question: {market.question}")
    return evidence
