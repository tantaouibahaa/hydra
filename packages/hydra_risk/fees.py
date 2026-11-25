"""Polymarket taker fee curve.

fee = C * feeRate * p * (1 - p), charged to takers only, rounded to 5 decimals
(https://docs.polymarket.com/trading/fees). Per-market parameters come from Gamma's
``feesEnabled`` / ``feeSchedule`` fields.
"""

from typing import Any

# Used when a market does not publish a fee schedule: the highest category rate, so that
# unknown markets are never assumed cheaper than they are.
CONSERVATIVE_FEE_RATE = 0.05


def polymarket_fee_estimate(price: float, size: float, fee_rate_bps: float) -> float:
    return taker_fee(price, size, fee_rate_bps / 10_000)


def taker_fee(price: float, size: float, fee_rate: float) -> float:
    if not 0 <= price <= 1:
        raise ValueError("price must be between 0 and 1")
    if size < 0:
        raise ValueError("size must be non-negative")
    if fee_rate < 0:
        raise ValueError("fee_rate must be non-negative")
    return round(size * fee_rate * price * (1 - price), 5)


def fee_rate_from_payload(payload: dict[str, Any] | None) -> float:
    """Taker fee rate for a Gamma market payload (0.0 when fees are disabled)."""
    payload = payload or {}
    if payload.get("feesEnabled") is False:
        return 0.0
    schedule = payload.get("feeSchedule")
    if isinstance(schedule, dict):
        try:
            return float(schedule.get("rate"))
        except (TypeError, ValueError):
            pass
    if payload.get("feesEnabled") is True:
        return CONSERVATIVE_FEE_RATE
    return CONSERVATIVE_FEE_RATE


def market_fee_rate(market: Any) -> float:
    """Accepts a CanonicalMarket (uses its raw Gamma payload) or a raw payload dict."""
    payload = market if isinstance(market, dict) else getattr(market, "raw_payload", None)
    return fee_rate_from_payload(payload)
