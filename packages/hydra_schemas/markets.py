import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CanonicalMarket(BaseModel):
    market_id: str
    raw_event_id: str | None = None
    polymarket_event_id: str | None = None
    condition_id: str | None = None
    token_ids: list[str] = Field(default_factory=list)
    slug: str | None = None
    question: str
    description: str | None = None
    rules_text: str | None = None
    resolution_source: str | None = None
    end_time: datetime | None = None
    category: str | None = None
    active: bool | None = None
    closed: bool | None = None
    negative_risk: bool | None = None
    tick_size: str | None = None
    fee_config: dict[str, Any] = Field(default_factory=dict)
    taker_order_delay: int | None = None
    group_key: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    # Derived views over the raw Gamma payload (kept as properties so every backend that
    # round-trips raw_payload gets them for free).
    @property
    def outcomes(self) -> list[str]:
        return _json_list(self.raw_payload.get("outcomes"))

    @property
    def outcome_prices(self) -> list[float]:
        prices: list[float] = []
        for value in _json_list(self.raw_payload.get("outcomePrices")):
            try:
                prices.append(float(value))
            except (TypeError, ValueError):
                return []
        return prices

    def token_for_outcome(self, outcome: str) -> str | None:
        for name, token_id in zip(self.outcomes, self.token_ids, strict=False):
            if name.strip().lower() == outcome.lower():
                return token_id
        return None

    @property
    def yes_token_id(self) -> str | None:
        return self.token_for_outcome("yes") or (self.token_ids[0] if self.token_ids else None)

    @property
    def no_token_id(self) -> str | None:
        return self.token_for_outcome("no") or (
            self.token_ids[1] if len(self.token_ids) > 1 else None
        )

    @property
    def tradable(self) -> bool:
        payload = self.raw_payload
        return (
            self.active is not False
            and self.closed is not True
            and payload.get("enableOrderBook", True) is not False
            and payload.get("acceptingOrders", True) is not False
            and len(self.token_ids) >= 2
        )

    @property
    def settlement_prices(self) -> dict[str, float] | None:
        """Token -> settlement value once a market is closed and resolved to 0/1."""
        prices = self.outcome_prices
        if not self.closed or len(prices) != len(self.token_ids) or not prices:
            return None
        if not all(price in (0.0, 1.0) for price in prices):
            return None
        return dict(zip(self.token_ids, prices, strict=False))


class MarketEvent(BaseModel):
    """A Gamma event: a group of related markets (mutually exclusive when neg-risk)."""

    event_id: str
    title: str
    slug: str | None = None
    neg_risk: bool = False
    neg_risk_augmented: bool = False
    end_time: datetime | None = None
    tags: list[str] = Field(default_factory=list)
    tag_ids: list[int] = Field(default_factory=list)
    volume_24h: float | None = None
    markets: list[CanonicalMarket] = Field(default_factory=list)


def _json_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip().startswith("["):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return []
        return decoded if isinstance(decoded, list) else []
    return []
