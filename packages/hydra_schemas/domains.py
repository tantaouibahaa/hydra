from pydantic import BaseModel, Field

from hydra_schemas.markets import CanonicalMarket


class WatchSource(BaseModel):
    source_id: str | None = None
    name: str
    url: str
    source_type: str = "html"
    tier: str = "authoritative"
    notes: str | None = None
    keywords: list[str] = Field(default_factory=list)
    # For html index pages: regex an item link's absolute URL must match to count as an item.
    item_url_pattern: str | None = None
    max_items: int = 50


class DomainConfig(BaseModel):
    domain_id: str
    label: str
    description: str
    gamma_tag_ids: list[int] = Field(default_factory=list)
    market_keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    source_domains: list[str] = Field(default_factory=list)
    watch_sources: list[WatchSource] = Field(default_factory=list)


class DomainMarketCandidate(BaseModel):
    domain_id: str
    market_id: str
    score: float
    matched_keywords: list[str] = Field(default_factory=list)
    matched_sources: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    market: CanonicalMarket


class DomainArtifactCounts(BaseModel):
    linked_source_events: int = 0
    unlinked_domain_source_events: int = 0
    book_states: int = 0
    links: int = 0
    signals: int = 0
    paper_decisions: int = 0


class SourceEventSummary(BaseModel):
    source_event_id: str
    source: str
    source_url: str | None = None
    title: str | None = None
    received_at: str


class MarketStateSummary(BaseModel):
    token_id: str
    observed_at: str
    best_bid: float | None = None
    best_ask: float | None = None
    spread: float | None = None
    requested_size: float
    display_price_risky: bool


class LinkSummary(BaseModel):
    source_event_id: str
    score: float
    matched_terms: list[str] = Field(default_factory=list)
    requires_manual_review: bool


class SignalSummary(BaseModel):
    signal_id: str
    strategy: str
    generated_at: str
    confidence: float
    recommended_action: str
    uncertainty_reason: str | None = None


class PaperIntentSummary(BaseModel):
    intent_id: str
    token_id: str
    side: str
    price: float
    size: float
    created_at: str


class DomainReplaySummary(BaseModel):
    domain_id: str
    domain_label: str
    market_id: str
    market_question: str | None = None
    domain_score: float | None = None
    counts: DomainArtifactCounts
    linked_source_events: list[SourceEventSummary] = Field(default_factory=list)
    unlinked_domain_source_events: list[SourceEventSummary] = Field(default_factory=list)
    book_states: list[MarketStateSummary] = Field(default_factory=list)
    links: list[LinkSummary] = Field(default_factory=list)
    signals: list[SignalSummary] = Field(default_factory=list)
    paper_decisions: list[PaperIntentSummary] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
