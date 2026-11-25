from datetime import datetime
from typing import Any

import httpx
from hydra_risk.liquidity import size_adjusted_fill_price
from hydra_schemas.books import BookLevel, ExecutableMarketState, OrderBookSnapshot


class ClobClient:
    def __init__(
        self, *, base_url: str = "https://clob.polymarket.com", timeout_seconds: float = 15.0
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def get_book(self, *, token_id: str) -> dict[str, Any]:
        response = httpx.get(
            f"{self.base_url}/book",
            params={"token_id": token_id},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("unexpected CLOB book response shape")
        return payload


def normalize_clob_book(
    payload: dict[str, Any],
    *,
    token_id: str | None = None,
    market_id: str | None = None,
    raw_event_id: str | None = None,
) -> OrderBookSnapshot:
    resolved_token_id = token_id or _first_string(
        payload, "token_id", "tokenId", "asset_id", "assetId"
    )
    if not resolved_token_id:
        raise ValueError("CLOB book payload is missing token id")

    resolved_market_id = market_id or _first_string(payload, "market", "market_id", "marketId")
    observed_at = _parse_observed_at(payload)
    return OrderBookSnapshot(
        market_id=resolved_market_id,
        token_id=resolved_token_id,
        observed_at=observed_at,
        bids=_normalize_levels(payload.get("bids")),
        asks=_normalize_levels(payload.get("asks")),
        raw_event_id=raw_event_id,
    )


def compute_executable_market_state(
    snapshot: OrderBookSnapshot,
    *,
    requested_size: float,
    wide_spread_threshold: float = 0.10,
) -> ExecutableMarketState:
    bids = sorted(snapshot.bids, key=lambda level: level.price, reverse=True)
    asks = sorted(snapshot.asks, key=lambda level: level.price)

    best_bid = bids[0].price if bids else None
    best_ask = asks[0].price if asks else None
    spread = None
    synthetic_midpoint = None
    if best_bid is not None and best_ask is not None:
        spread = best_ask - best_bid
        synthetic_midpoint = (best_bid + best_ask) / 2

    buy_fill_price = size_adjusted_fill_price(
        [(level.price, level.size) for level in asks],
        requested_size,
    )
    sell_fill_price = size_adjusted_fill_price(
        [(level.price, level.size) for level in bids],
        requested_size,
    )

    return ExecutableMarketState(
        market_id=snapshot.market_id,
        token_id=snapshot.token_id,
        observed_at=snapshot.observed_at,
        best_bid=best_bid,
        best_ask=best_ask,
        synthetic_midpoint=synthetic_midpoint,
        spread=spread,
        buy_fill_price=buy_fill_price,
        sell_fill_price=sell_fill_price,
        requested_size=requested_size,
        display_price_risky=spread is not None and spread > wide_spread_threshold,
        depth_available_for_buy=buy_fill_price is not None,
        depth_available_for_sell=sell_fill_price is not None,
    )


def _normalize_levels(value: Any) -> list[BookLevel]:
    if not isinstance(value, list):
        return []

    levels: list[BookLevel] = []
    for item in value:
        if isinstance(item, dict):
            price = _float_or_none(item.get("price"))
            size = _float_or_none(item.get("size"))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            price = _float_or_none(item[0])
            size = _float_or_none(item[1])
        else:
            continue

        if price is None or size is None:
            continue
        levels.append(BookLevel(price=price, size=size))
    return levels


def _first_string(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            stripped = str(value).strip()
            if stripped:
                return stripped
    return None


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_observed_at(payload: dict[str, Any]) -> datetime:
    value = _first_string(payload, "timestamp", "observed_at", "observedAt")
    if value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    return datetime.now().astimezone()
