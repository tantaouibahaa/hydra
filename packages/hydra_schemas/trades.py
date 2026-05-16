from datetime import datetime, timezone
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, Field


class MarketTrade(BaseModel):
    trade_id: str
    raw_event_id: str | None = None
    proxy_wallet: str | None = None
    side: str | None = None
    asset: str | None = None
    condition_id: str | None = None
    size: float
    price: float
    timestamp: int | None = None
    observed_at: datetime | None = None
    title: str | None = None
    slug: str | None = None
    event_slug: str | None = None
    outcome: str | None = None
    outcome_index: int | None = None
    transaction_hash: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class HolderPosition(BaseModel):
    holder_id: str
    raw_event_id: str | None = None
    token: str
    proxy_wallet: str | None = None
    asset: str | None = None
    amount: float
    outcome_index: int | None = None
    name: str | None = None
    pseudonym: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


def deterministic_trade_id(payload: dict[str, Any]) -> str:
    explicit = _first_string(payload, "id", "tradeId", "trade_id", "transactionHash")
    if explicit:
        return explicit
    key = ":".join(
        [
            _first_string(payload, "proxyWallet") or "",
            _first_string(payload, "asset") or "",
            _first_string(payload, "conditionId") or "",
            str(payload.get("timestamp") or ""),
            str(payload.get("price") or ""),
            str(payload.get("size") or ""),
        ]
    )
    return str(uuid5(NAMESPACE_URL, f"polymarket-trade:{key}"))


def timestamp_to_datetime(timestamp: int | None) -> datetime | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc)


def _first_string(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            stripped = str(value).strip()
            if stripped:
                return stripped
    return None

