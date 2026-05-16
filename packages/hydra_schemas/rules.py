from pydantic import BaseModel, Field


class ParsedRule(BaseModel):
    market_id: str
    parser_version: str
    primary_source: str | None = None
    resolution_deadline: str | None = None
    allowed_edge_cases: list[str] = Field(default_factory=list)
    excluded_edge_cases: list[str] = Field(default_factory=list)
    regulation_time_only: bool | None = None
    measurement_window: str | None = None
    source_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    ambiguity_flags: list[str] = Field(default_factory=list)
    requires_manual_review: bool = True
    evidence: list[str] = Field(default_factory=list)

