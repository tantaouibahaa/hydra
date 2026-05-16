from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class SourceDocument:
    source: str
    url: str
    title: str | None
    observed_at: datetime | None
    body: str

