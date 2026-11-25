import json
from datetime import datetime
from typing import Any

from hydra_core.http import http_get
from hydra_schemas.markets import CanonicalMarket, MarketEvent


class GammaClient:
    def __init__(self, *, base_url: str, timeout_seconds: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def list_markets(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
        active: bool | None = True,
        closed: bool | None = False,
        tag_id: int | None = None,
        category: str | None = None,
        order: str | None = None,
        ascending: bool | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if active is not None:
            params["active"] = str(active).lower()
        if closed is not None:
            params["closed"] = str(closed).lower()
        if tag_id is not None:
            params["tag_id"] = tag_id
        if category is not None:
            params["category"] = category
        if order is not None:
            params["order"] = order
        if ascending is not None:
            params["ascending"] = str(ascending).lower()
        if extra_params:
            params.update(extra_params)

        response = http_get(
            f"{self.base_url}/markets",
            params=params,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict) and isinstance(payload.get("markets"), list):
            return payload["markets"]
        raise ValueError("unexpected Gamma markets response shape")

    def list_events(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        active: bool | None = True,
        closed: bool | None = False,
        tag_id: int | None = None,
        order: str | None = "volume24hr",
        ascending: bool | None = False,
        extra_params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if active is not None:
            params["active"] = str(active).lower()
        if closed is not None:
            params["closed"] = str(closed).lower()
        if tag_id is not None:
            params["tag_id"] = tag_id
        if order is not None:
            params["order"] = order
        if ascending is not None:
            params["ascending"] = str(ascending).lower()
        if extra_params:
            params.update(extra_params)
        response = http_get(f"{self.base_url}/events", params=params, timeout=self.timeout_seconds)
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, list):
            return payload
        raise ValueError("unexpected Gamma events response shape")

    def iter_events(self, *, pages: int = 1, page_size: int = 50, **filters: Any):
        for page in range(pages):
            batch = self.list_events(limit=page_size, offset=page * page_size, **filters)
            yield from batch
            if len(batch) < page_size:
                return

    def list_tags(self, *, limit: int = 300, offset: int = 0) -> list[dict[str, Any]]:
        response = http_get(
            f"{self.base_url}/tags",
            params={"limit": limit, "offset": offset},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, list):
            return payload
        raise ValueError("unexpected Gamma tags response shape")


def normalize_gamma_event(payload: dict[str, Any]) -> MarketEvent:
    event_id = _first_string(payload, "id")
    if not event_id:
        raise ValueError("Gamma event payload is missing id")
    tags = [tag for tag in payload.get("tags") or [] if isinstance(tag, dict)]
    markets: list[CanonicalMarket] = []
    for market_payload in payload.get("markets") or []:
        if not isinstance(market_payload, dict):
            continue
        enriched = dict(market_payload)
        enriched.setdefault("eventId", event_id)
        try:
            markets.append(normalize_gamma_market(enriched))
        except ValueError:
            continue
    volume = payload.get("volume24hr")
    return MarketEvent(
        event_id=event_id,
        title=_first_string(payload, "title", "slug") or event_id,
        slug=_first_string(payload, "slug"),
        neg_risk=bool(payload.get("negRisk") or payload.get("enableNegRisk")),
        neg_risk_augmented=bool(payload.get("negRiskAugmented")),
        end_time=_parse_datetime(_first_string(payload, "endDate")),
        tags=[str(tag.get("label") or tag.get("slug") or "") for tag in tags],
        tag_ids=[int(tag["id"]) for tag in tags if str(tag.get("id", "")).isdigit()],
        volume_24h=float(volume) if isinstance(volume, (int, float)) else None,
        markets=markets,
    )


def normalize_gamma_market(
    payload: dict[str, Any],
    *,
    raw_event_id: str | None = None,
) -> CanonicalMarket:
    market_id = _first_string(payload, "id", "marketId", "market_id")
    if not market_id:
        raise ValueError("Gamma market payload is missing id")

    question = _first_string(payload, "question", "title", "name")
    if not question:
        raise ValueError(f"Gamma market {market_id} is missing question/title")

    polymarket_event_id = _extract_event_id(payload)
    rules_text = _first_string(payload, "rules", "resolutionDetails", "resolution_details")
    description = _first_string(payload, "description", "subtitle")

    return CanonicalMarket(
        market_id=market_id,
        raw_event_id=raw_event_id,
        polymarket_event_id=polymarket_event_id,
        condition_id=_first_string(payload, "conditionId", "condition_id"),
        token_ids=_extract_token_ids(payload),
        slug=_first_string(payload, "slug"),
        question=question,
        description=description,
        rules_text=rules_text,
        resolution_source=_first_string(payload, "resolutionSource", "resolution_source"),
        end_time=_parse_datetime(_first_string(payload, "endDate", "end_date", "endTime")),
        category=_extract_category(payload),
        active=_first_bool(payload, "active"),
        closed=_first_bool(payload, "closed"),
        negative_risk=_first_bool(payload, "negRisk", "negativeRisk", "negative_risk"),
        tick_size=_first_string(payload, "tickSize", "tick_size", "minimumTickSize"),
        fee_config=_extract_fee_config(payload),
        taker_order_delay=_first_int(payload, "takerOrderDelay", "taker_order_delay"),
        group_key=_first_string(payload, "groupItemTitle", "groupKey", "group_key"),
        raw_payload=payload,
    )


def _first_string(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            stripped = value.strip()
            if stripped:
                return stripped
        elif isinstance(value, (int, float)):
            return str(value)
    return None


def _first_bool(payload: dict[str, Any], *keys: str) -> bool | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
    return None


def _first_int(payload: dict[str, Any], *keys: str) -> int | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return None


def _extract_event_id(payload: dict[str, Any]) -> str | None:
    direct = _first_string(payload, "eventId", "event_id")
    if direct:
        return direct
    events = payload.get("events")
    if isinstance(events, list) and events:
        first = events[0]
        if isinstance(first, dict):
            return _first_string(first, "id", "eventId", "event_id")
    return None


def _extract_token_ids(payload: dict[str, Any]) -> list[str]:
    token_ids: list[str] = []
    for key in ("clobTokenIds", "clob_token_ids", "tokenIds", "token_ids"):
        value = payload.get(key)
        token_ids.extend(_coerce_string_list(value))

    tokens = payload.get("tokens")
    if isinstance(tokens, list):
        for token in tokens:
            if isinstance(token, dict):
                token_id = _first_string(token, "token_id", "tokenId", "id")
                if token_id:
                    token_ids.append(token_id)
            elif isinstance(token, str):
                token_ids.append(token)

    return list(dict.fromkeys(token_ids))


def _coerce_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                decoded = json.loads(stripped)
            except json.JSONDecodeError:
                return [stripped]
            return _coerce_string_list(decoded)
        return [part.strip() for part in stripped.split(",") if part.strip()]
    return [str(value)]


def _extract_category(payload: dict[str, Any]) -> str | None:
    direct = _first_string(payload, "category", "categorySlug")
    if direct:
        return direct
    categories = payload.get("categories")
    if isinstance(categories, list) and categories:
        first = categories[0]
        if isinstance(first, dict):
            return _first_string(first, "slug", "name")
        if isinstance(first, str):
            return first
    return None


def _extract_fee_config(payload: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "fee",
        "fees",
        "feesEnabled",
        "feeSchedule",
        "feeType",
        "feeRateBps",
        "makerBaseFee",
        "takerBaseFee",
        "rewards",
        "rewardConfig",
    )
    return {key: payload[key] for key in keys if key in payload and payload[key] is not None}


def _parse_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None
