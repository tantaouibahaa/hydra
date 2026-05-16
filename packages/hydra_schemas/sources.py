from datetime import datetime

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class SourceEvent(BaseModel):
    source_event_id: str
    raw_event_id: str | None = None
    source: str
    source_type: str
    source_url: str | None = None
    title: str | None = None
    observed_at: datetime | None = None
    received_at: datetime = Field(default_factory=utc_now)
    text: str
    payload_hash: str | None = None
    source_tier: str = "authoritative"
    extracted_entities: list[str] = Field(default_factory=list)

