from typing import Any

from hydra_core.http import http_get
from hydra_schemas.trades import (
    HolderPosition,
    MarketTrade,
    deterministic_trade_id,
    timestamp_to_datetime,
)


class DataApiClient:
    def __init__(
        self, *, base_url: str = "https://data-api.polymarket.com", timeout_seconds: float = 15.0
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def list_trades(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
        market: str | None = None,
        user: str | None = None,
        side: str | None = None,
        taker_only: bool | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if market:
            params["market"] = market
        if user:
            params["user"] = user
        if side:
            params["side"] = side.upper()
        if taker_only is not None:
            params["takerOnly"] = str(taker_only).lower()
        return self._get_list("/trades", params=params)

    def list_holders(
        self,
        *,
        market: str,
        limit: int = 20,
        min_balance: int = 1,
    ) -> list[dict[str, Any]]:
        return self._get_list(
            "/holders",
            params={"market": market, "limit": limit, "minBalance": min_balance},
        )

    def _get_list(self, path: str, *, params: dict[str, Any]) -> list[dict[str, Any]]:
        response = http_get(f"{self.base_url}{path}", params=params, timeout=self.timeout_seconds)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list):
            raise ValueError(f"unexpected Data API response shape for {path}")
        return payload


def normalize_trade(payload: dict[str, Any], *, raw_event_id: str | None = None) -> MarketTrade:
    timestamp = _int_or_none(payload.get("timestamp"))
    return MarketTrade(
        trade_id=deterministic_trade_id(payload),
        raw_event_id=raw_event_id,
        proxy_wallet=_first_string(payload, "proxyWallet"),
        side=_first_string(payload, "side"),
        asset=_first_string(payload, "asset"),
        condition_id=_first_string(payload, "conditionId"),
        size=_float_required(payload, "size"),
        price=_float_required(payload, "price"),
        timestamp=timestamp,
        observed_at=timestamp_to_datetime(timestamp),
        title=_first_string(payload, "title"),
        slug=_first_string(payload, "slug"),
        event_slug=_first_string(payload, "eventSlug"),
        outcome=_first_string(payload, "outcome"),
        outcome_index=_int_or_none(payload.get("outcomeIndex")),
        transaction_hash=_first_string(payload, "transactionHash"),
        raw_payload=payload,
    )


def normalize_holders_response(
    payload: dict[str, Any],
    *,
    raw_event_id: str | None = None,
) -> list[HolderPosition]:
    token = _first_string(payload, "token")
    holders = payload.get("holders")
    if not token:
        raise ValueError("holder response is missing token")
    if not isinstance(holders, list):
        raise ValueError("holder response is missing holders list")

    normalized: list[HolderPosition] = []
    for holder in holders:
        if not isinstance(holder, dict):
            continue
        proxy_wallet = _first_string(holder, "proxyWallet")
        asset = _first_string(holder, "asset")
        amount = _float_required(holder, "amount")
        holder_key = f"{token}:{proxy_wallet or ''}:{asset or ''}:{amount}"
        normalized.append(
            HolderPosition(
                holder_id=holder_key,
                raw_event_id=raw_event_id,
                token=token,
                proxy_wallet=proxy_wallet,
                asset=asset,
                amount=amount,
                outcome_index=_int_or_none(holder.get("outcomeIndex")),
                name=_first_string(holder, "name"),
                pseudonym=_first_string(holder, "pseudonym"),
                raw_payload=holder,
            )
        )
    return normalized


def _first_string(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            stripped = str(value).strip()
            if stripped:
                return stripped
    return None


def _float_required(payload: dict[str, Any], key: str) -> float:
    try:
        return float(payload[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"payload is missing numeric {key}") from exc


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
