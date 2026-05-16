from hydra_domains.sources import configured_source_ids
from hydra_schemas.domains import (
    DomainArtifactCounts,
    DomainConfig,
    DomainReplaySummary,
    LinkSummary,
    MarketStateSummary,
    PaperIntentSummary,
    SignalSummary,
    SourceEventSummary,
)
from hydra_storage.local_metadata import LocalMetadataStore


def build_domain_replay_summary(
    *,
    store: LocalMetadataStore,
    config: DomainConfig,
    market_id: str,
) -> DomainReplaySummary:
    market = next(
        (item for item in reversed(store.list_canonical_markets()) if item.market_id == market_id),
        None,
    )
    candidate = next(
        (
            item
            for item in reversed(store.list_domain_market_candidates())
            if item.domain_id == config.domain_id and item.market_id == market_id
        ),
        None,
    )
    if market is None and candidate is not None:
        market = candidate.market

    links = _dedupe_links(
        [link for link in store.list_market_source_links() if link.market_id == market_id]
    )
    signals = _dedupe_by_id(
        [signal for signal in store.list_signals() if signal.market_id == market_id],
        "signal_id",
    )
    book_states = [
        state
        for state in store.list_executable_market_states()
        if state.market_id == market_id
    ]
    paper_decisions = _dedupe_by_id(
        [intent for intent in store.list_order_intents() if intent.market_id == market_id],
        "intent_id",
    )

    linked_source_ids = {
        *[link.source_event_id for link in links],
        *[source_id for signal in signals for source_id in signal.source_event_ids],
    }
    domain_source_ids = configured_source_ids(config)
    source_events = _dedupe_by_id(store.list_source_events(), "source_event_id")
    linked_source_events = [
        event for event in source_events if event.source_event_id in linked_source_ids
    ]
    unlinked_domain_source_events = [
        event
        for event in source_events
        if event.source in domain_source_ids and event.source_event_id not in linked_source_ids
    ]

    missing: list[str] = []
    if market is None:
        missing.append("market")
    if not linked_source_events:
        missing.append("linked_source_events")
    if not book_states:
        missing.append("book_states")
    if not links:
        missing.append("links")
    if not signals:
        missing.append("signals")
    if not paper_decisions:
        missing.append("paper_decisions")

    return DomainReplaySummary(
        domain_id=config.domain_id,
        domain_label=config.label,
        market_id=market_id,
        market_question=market.question if market else None,
        domain_score=candidate.score if candidate else None,
        counts=DomainArtifactCounts(
            linked_source_events=len(linked_source_events),
            unlinked_domain_source_events=len(unlinked_domain_source_events),
            book_states=len(book_states),
            links=len(links),
            signals=len(signals),
            paper_decisions=len(paper_decisions),
        ),
        linked_source_events=[_source_event_summary(event) for event in linked_source_events],
        unlinked_domain_source_events=[
            _source_event_summary(event) for event in unlinked_domain_source_events
        ],
        book_states=[_market_state_summary(state) for state in book_states],
        links=[
            LinkSummary(
                source_event_id=link.source_event_id,
                score=link.score,
                matched_terms=link.matched_terms,
                requires_manual_review=link.requires_manual_review,
            )
            for link in links
        ],
        signals=[
            SignalSummary(
                signal_id=signal.signal_id,
                strategy=signal.strategy,
                generated_at=signal.generated_at.isoformat(),
                confidence=signal.confidence,
                recommended_action=signal.recommended_action,
                uncertainty_reason=signal.uncertainty_reason,
            )
            for signal in signals
        ],
        paper_decisions=[
            PaperIntentSummary(
                intent_id=intent.intent_id,
                token_id=intent.token_id,
                side=intent.side,
                price=intent.price,
                size=intent.size,
                created_at=intent.created_at.isoformat(),
            )
            for intent in paper_decisions
        ],
        missing=missing,
    )


def _source_event_summary(event) -> SourceEventSummary:
    return SourceEventSummary(
        source_event_id=event.source_event_id,
        source=event.source,
        source_url=event.source_url,
        title=event.title,
        received_at=event.received_at.isoformat(),
    )


def _market_state_summary(state) -> MarketStateSummary:
    return MarketStateSummary(
        token_id=state.token_id,
        observed_at=state.observed_at.isoformat(),
        best_bid=state.best_bid,
        best_ask=state.best_ask,
        spread=state.spread,
        requested_size=state.requested_size,
        display_price_risky=state.display_price_risky,
    )


def _dedupe_by_id(items, attribute: str):
    by_id = {}
    for item in items:
        by_id[getattr(item, attribute)] = item
    return list(by_id.values())


def _dedupe_links(links):
    by_id = {}
    for link in links:
        by_id[(link.source_event_id, link.market_id)] = link
    return list(by_id.values())
