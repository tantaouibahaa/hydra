import re

from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.sources import SourceEvent

STOPWORDS = {
    *"""
    about above after again against all also am an and any are as at available based be
    because been before being below between both but by can count could deadline did do
    does doing down during each either else ever every few for from further get had has
    have having he her here hers him his how however if in into is it its itself just
    least less like made make many market may might more most much must my no nor not
    notice now of off official on once one only or other our out over own page per
    product publish published publishes reporting resolve resolved resolution said same
    say says shall she should since so some such than that the their them then there
    these they this those through to too under until up upon very was we were what when
    where whether which while who whom why will with within without would yes you your
    new week weeks day days today year years time times date dates first last next
    january february march april may june july august september october november december
    monday tuesday wednesday thursday friday saturday sunday announces announced issues
    statement statements release releases press update updates meeting meetings open
    scheduled committee working group informal federal reserve board commission
    department agency government united states national office http https www gov htm
    html com org news announce continue country house white section president
    presidential executive order orders including state subject general act amended issued
    effect effective need global part protection evidence impose reduce purpose pursuant
    hereby authority law laws public people american policy secretary administration
    """.split()
}
DOMAIN_RE = re.compile(
    r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:gov|com|org|net|edu|int))"
)
SOURCE_DOMAIN_BONUS = 0.25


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
        domain_match = _source_domain_matches(source_event, market_text)
        # Require a specific shared term; when the rules name this source a shorter one
        # (an acronym such as "fomc") is enough.
        # The shared term must also be about the market's subject (its question), not just
        # resolution boilerplate.
        salient_length = 4 if domain_match else 5
        question_terms = _terms(market.question)
        if not any(
            len(term) >= salient_length and term in question_terms for term in matched_terms
        ):
            continue

        score = len(matched_terms) / max(min(len(market_terms), 25), 1)
        if domain_match:
            score += SOURCE_DOMAIN_BONUS
        score = min(score, 1.0)
        if score < min_score:
            continue

        links.append(
            MarketSourceLink(
                source_event_id=source_event.source_event_id,
                market_id=market.market_id,
                score=score,
                matched_terms=matched_terms,
                evidence=_evidence(source_event, market, matched_terms)
                + (
                    [f"source domain {domain_match} is the market's resolution source"]
                    if domain_match
                    else []
                ),
                requires_manual_review=score < 0.30 or not domain_match or len(matched_terms) < 2,
            )
        )

    return sorted(links, key=lambda link: link.score, reverse=True)


def _terms(text: str) -> set[str]:
    terms = set()
    for raw in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", text.lower()):
        token = raw.strip("-")
        if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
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


def _source_domain_matches(source_event: SourceEvent, market_text: str) -> str | None:
    """Return the source's domain when the market text names it as a resolution source."""
    if not source_event.source_url:
        return None
    source_host = source_event.source_url.split("//", 1)[-1].split("/", 1)[0].lower()
    source_host = source_host.removeprefix("www.")
    for match in DOMAIN_RE.findall(market_text.lower()):
        if source_host == match or source_host.endswith("." + match):
            return source_host
    return None
