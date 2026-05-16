from datetime import datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class StoredPayload(BaseModel):
    object_path: str
    payload_hash: str
    byte_count: int


class RawEventEnvelope(BaseModel):
    event_id: str
    source: str
    source_type: str
    source_url: str | None = None
    received_at: datetime = Field(default_factory=utc_now)
    observed_at: datetime | None = None
    payload_hash: str
    raw_object_path: str
    parser_version: str = "unparsed"
    ingest_version: str = "hydra-v1"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_stored_payload(
        cls,
        *,
        source: str,
        source_type: str,
        stored_payload: StoredPayload,
        source_url: str | None = None,
        observed_at: datetime | None = None,
        parser_version: str = "unparsed",
        metadata: dict[str, Any] | None = None,
    ) -> "RawEventEnvelope":
        event_id = str(uuid5(NAMESPACE_URL, f"{source}:{stored_payload.payload_hash}"))
        return cls(
            event_id=event_id,
            source=source,
            source_type=source_type,
            source_url=source_url,
            observed_at=observed_at,
            payload_hash=stored_payload.payload_hash,
            raw_object_path=stored_payload.object_path,
            parser_version=parser_version,
            metadata=metadata or {},
        )

