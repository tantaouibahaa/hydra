import re

from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.rules import ParsedRule

PARSER_VERSION = "rules-v0.1"
URL_RE = re.compile(r"https?://[^\s)>\]]+")


def parse_market_rules(market: CanonicalMarket) -> ParsedRule:
    text = "\n".join(
        part
        for part in (
            market.question,
            market.description,
            market.rules_text,
            market.resolution_source,
        )
        if part
    )
    evidence: list[str] = []
    ambiguity_flags: list[str] = []

    primary_source = _extract_primary_source(text)
    if primary_source:
        evidence.append(primary_source)
    else:
        ambiguity_flags.append("missing_primary_source")

    regulation_time_only = None
    lowered = text.lower()
    if "regulation time" in lowered:
        regulation_time_only = True
        evidence.append("mentions regulation time")
    elif "including overtime" in lowered or "overtime included" in lowered:
        regulation_time_only = False
        evidence.append("mentions overtime inclusion")

    allowed_edge_cases = _sentences_containing(text, ("will resolve", "will be resolved"))
    excluded_edge_cases = _sentences_containing(text, ("will not", "does not include", "excluded"))

    confidence = 0.3
    if primary_source:
        confidence += 0.35
    if allowed_edge_cases:
        confidence += 0.15
    if market.end_time:
        confidence += 0.1
    if regulation_time_only is not None:
        confidence += 0.1
    confidence = min(confidence, 1.0)

    requires_manual_review = confidence < 0.75 or bool(ambiguity_flags)
    return ParsedRule(
        market_id=market.market_id,
        parser_version=PARSER_VERSION,
        primary_source=primary_source,
        resolution_deadline=market.end_time.isoformat() if market.end_time else None,
        allowed_edge_cases=allowed_edge_cases,
        excluded_edge_cases=excluded_edge_cases,
        regulation_time_only=regulation_time_only,
        measurement_window=_extract_measurement_window(text),
        source_confidence=confidence,
        ambiguity_flags=ambiguity_flags,
        requires_manual_review=requires_manual_review,
        evidence=evidence,
    )


def _extract_primary_source(text: str) -> str | None:
    url_match = URL_RE.search(text)
    if url_match:
        return url_match.group(0).rstrip(".,")

    for sentence in _split_sentences(text):
        lowered = sentence.lower()
        if any(generic in lowered for generic in ("available reporting", "credible reporting")):
            continue
        if "according to" in lowered or "based on" in lowered or "source" in lowered:
            return sentence
    return None


def _extract_measurement_window(text: str) -> str | None:
    patterns = (
        r"between\s+[^.]+",
        r"from\s+[^.]+\s+to\s+[^.]+",
        r"on\s+[A-Z][^.]+",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0).strip()
    return None


def _sentences_containing(text: str, needles: tuple[str, ...]) -> list[str]:
    matches: list[str] = []
    for sentence in _split_sentences(text):
        lowered = sentence.lower()
        if any(needle in lowered for needle in needles):
            matches.append(sentence)
    return matches


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
