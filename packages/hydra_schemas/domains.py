from pydantic import BaseModel, Field

from hydra_schemas.markets import CanonicalMarket


class WatchSource(BaseModel):
    name: str
    url: str
    source_type: str = "html"
    tier: str = "authoritative"
    notes: str | None = None
    keywords: list[str] = Field(default_factory=list)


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
