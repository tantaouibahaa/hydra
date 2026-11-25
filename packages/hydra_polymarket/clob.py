from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from hydra_core.http import http_get, http_post_json
from hydra_risk.liquidity import size_adjusted_fill_price
from hydra_schemas.books import BookLevel, ExecutableMarketState, OrderBookSnapshot


class ClobClient:
    def __init__(
        self,
        *,
        base_url: str = "https://clob.polymarket.com",
        timeout_seconds: float = 15.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def get_book(self, *, token_id: str) -> dict[str, Any]:
        response = http_get(
            f"{self.base_url}/book",
            params={"token_id": token_id},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("unexpected CLOB book response shape")
        return payload

    def get_books(self, *, token_ids: list[str], batch_size: int = 100) -> list[dict[str, Any]]:
        """Fetch many books with the batch endpoint (POST /books)."""
        books: list[dict[str, Any]] = []
        for start in range(0, len(token_ids), batch_size):
            chunk = token_ids[start : start + batch_size]
            response = http_post_json(
                f"{self.base_url}/books",
                json_body=[{"token_id": token_id} for token_id in chunk],
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                raise ValueError("unexpected CLOB /books response shape")
            books.extend(item for item in payload if isinstance(item, dict))
        return books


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
    book_hash = _first_string(payload, "hash")
    return OrderBookSnapshot(
        snapshot_id=book_snapshot_id(resolved_token_id, observed_at, book_hash),
        market_id=resolved_market_id,
        token_id=resolved_token_id,
        observed_at=observed_at,
        bids=_normalize_levels(payload.get("bids")),
        asks=_normalize_levels(payload.get("asks")),
        raw_event_id=raw_event_id,
        book_hash=book_hash,
        tick_size=_float_or_none(payload.get("tick_size")),
    )


def book_snapshot_id(token_id: str, observed_at: datetime, book_hash: str | None = None) -> str:
    return str(uuid5(NAMESPACE_URL, f"book:{token_id}:{observed_at.isoformat()}:{book_hash or ''}"))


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
        snapshot_id=snapshot.snapshot_id,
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


def parse_timestamp(value: Any) -> datetime | None:
    """Parse CLOB timestamps: epoch milliseconds (live REST/WS), epoch seconds, or ISO-8601."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _from_epoch(float(value))
    text = str(value).strip()
    if not text:
        return None
    try:
        return _from_epoch(float(text))
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _from_epoch(number: float) -> datetime:
    # Values above ~1e11 cannot be seconds (year 5138+), so treat them as milliseconds.
    seconds = number / 1000.0 if abs(number) >= 1e11 else number
    return datetime.fromtimestamp(seconds, tz=UTC)


def _parse_observed_at(payload: dict[str, Any]) -> datetime:
    for key in ("timestamp", "observed_at", "observedAt"):
        parsed = parse_timestamp(payload.get(key))
        if parsed is not None:
            return parsed
    return datetime.now(UTC)
