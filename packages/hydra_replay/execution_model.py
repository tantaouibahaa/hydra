"""Latency-aware paper execution and PnL attribution against replayed books.

A paper intent decided at time ``t`` is filled against the book Hydra had received at
``t + latency`` (walking depth up to the intent's limit, so fills can be partial or missed)
and marked against the book at ``t + horizon``. PnL is decomposed so that, for a buy::

    net = alpha - latency_cost - spread_cost - depth_slippage - exit_cost - fee

    alpha          = (mark_mid - decision_mid) * q      what the signal predicted
    latency_cost   = (fill_mid - decision_mid) * q      mid drift while the order travelled
    spread_cost    = (touch - fill_mid) * q             crossing half the spread
    depth_slippage = (fill_price - touch) * q           walking past the best level
    exit_cost      = (mark_mid - exit_price) * q        crossing back out at the mark
    fee            = Polymarket taker fee curve on the entry

Sells mirror the signs. ``opportunity_cost`` is the alpha forgone on the unfilled part.
Nothing here places orders: it is simulation over recorded market data only.
"""

import bisect
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from hydra_risk.fees import taker_fee
from hydra_schemas.books import BookLevel, OrderBookSnapshot
from hydra_schemas.execution import FillAttribution, OrderIntent, SimulatedFill

LATENCY_GRID: tuple[float, ...] = (0.0, 1.0, 5.0, 30.0, 300.0)
DEFAULT_LATENCY = 1.0
DEFAULT_HORIZON = 300.0

BookAt = Callable[[str, datetime], OrderBookSnapshot | None]


def latency_bucket(seconds: float) -> str:
    if seconds <= 0:
        return "0s"
    if seconds < 60:
        return f"{seconds:g}s"
    return f"{seconds / 60:g}m"


def mid(book: OrderBookSnapshot | None) -> float | None:
    if book is None or not book.bids or not book.asks:
        return None
    best_bid = max(level.price for level in book.bids)
    best_ask = min(level.price for level in book.asks)
    return (best_bid + best_ask) / 2


def _levels(book: OrderBookSnapshot, side: str) -> list[BookLevel]:
    if side == "buy":
        return sorted(book.asks, key=lambda level: level.price)
    return sorted(book.bids, key=lambda level: level.price, reverse=True)


def walk(
    book: OrderBookSnapshot | None, side: str, size: float, limit: float | None = None
) -> tuple[float, float | None, float | None]:
    """Take liquidity up to ``size`` and ``limit``. Returns (filled, avg_price, touch)."""
    if book is None:
        return 0.0, None, None
    levels = _levels(book, side)
    touch = levels[0].price if levels else None
    filled = 0.0
    notional = 0.0
    for level in levels:
        if limit is not None and (
            (side == "buy" and level.price > limit + 1e-12)
            or (side == "sell" and level.price < limit - 1e-12)
        ):
            break
        take = min(level.size, size - filled)
        filled += take
        notional += take * level.price
        if filled >= size - 1e-12:
            break
    return filled, (notional / filled if filled > 0 else None), touch


def limit_price(intent: OrderIntent) -> float:
    if intent.side == "buy":
        return min(1.0, intent.price * (1 + intent.max_slippage_bps / 10_000))
    return max(0.0, intent.price * (1 - intent.max_slippage_bps / 10_000))


def simulate_fill_from_book(
    intent: OrderIntent,
    book: OrderBookSnapshot | None,
    *,
    latency_seconds: float,
    simulated_at: datetime,
    scenario: str = "primary",
) -> SimulatedFill:
    if intent.mode != "paper":
        raise ValueError("only paper intents can be simulated")
    filled, price, _ = walk(book, intent.side, intent.size, limit_price(intent))
    if book is None:
        status, reason = "missed", "no book recorded at fill time"
    elif filled <= 0:
        status, reason = "missed", "no liquidity inside the limit price"
    elif filled < intent.size - 1e-9:
        status, reason = "partial", f"filled {filled:g} of {intent.size:g} inside the limit"
    else:
        status, reason = "filled", None
    return SimulatedFill(
        fill_id=str(
            uuid5(NAMESPACE_URL, f"fill:{intent.intent_id}:{scenario}:{latency_seconds:g}")
        ),
        intent_id=intent.intent_id,
        market_id=intent.market_id,
        token_id=intent.token_id,
        side=intent.side,
        status=status,
        requested_price=intent.price,
        requested_size=intent.size,
        fill_price=price,
        filled_size=filled,
        reason=reason,
        simulated_at=simulated_at,
        latency_seconds=latency_seconds,
        snapshot_id=book.snapshot_id if book else None,
        scenario=scenario,
    )


def attribute_fill(
    *,
    intent: OrderIntent,
    fill: SimulatedFill,
    decision_book: OrderBookSnapshot | None,
    fill_book: OrderBookSnapshot | None,
    mark_book: OrderBookSnapshot | None,
    fee_rate: float,
    strategy: str | None = None,
    settlement_price: float | None = None,
) -> FillAttribution:
    side = intent.side
    sign = 1.0 if side == "buy" else -1.0
    q = fill.filled_size
    m0, m1, m2 = mid(decision_book), mid(fill_book), mid(mark_book)
    _, _, touch = walk(fill_book, side, max(q, 1e-9)) if fill_book else (0.0, None, None)
    exit_side = "sell" if side == "buy" else "buy"
    exit_filled, exit_price, _ = walk(mark_book, exit_side, q) if q > 0 else (0.0, None, None)
    if exit_filled < q - 1e-9:
        exit_price = None

    def diff(a: float | None, b: float | None) -> float | None:
        return None if a is None or b is None else sign * (a - b) * q

    fill_price = fill.fill_price
    fee = taker_fee(fill_price, q, fee_rate) if fill_price is not None and q > 0 else 0.0
    alpha = diff(m2, m0)
    latency_cost = diff(m1, m0)
    spread_cost = diff(touch, m1)
    depth_slippage = diff(fill_price, touch)
    slippage_vs_mid = diff(fill_price, m0)
    exit_cost = diff(m2, exit_price)
    net = None
    if exit_price is not None and fill_price is not None:
        net = sign * (exit_price - fill_price) * q - fee
    elif q == 0:
        net = 0.0
    unfilled = max(intent.size - q, 0.0)
    opportunity = None if m0 is None or m2 is None else sign * (m2 - m0) * unfilled
    settlement_pnl = None
    if settlement_price is not None and fill_price is not None:
        settlement_pnl = sign * (settlement_price - fill_price) * q - fee
    latency = fill.latency_seconds or 0.0
    return FillAttribution(
        fill_id=fill.fill_id,
        intent_id=intent.intent_id,
        market_id=intent.market_id,
        token_id=intent.token_id,
        side=side,
        status=fill.status,
        entry_price=fill_price,
        mark_price=exit_price,
        filled_size=q,
        mark_to_market_pnl=net,
        basis="exit_at_size_adjusted_book" if exit_price is not None else "unmarked",
        scenario=fill.scenario,
        strategy=strategy,
        requested_size=intent.size,
        fill_ratio=q / intent.size if intent.size else None,
        latency_seconds=latency,
        latency_bucket=latency_bucket(latency),
        decision_mid=m0,
        fill_mid=m1,
        mark_mid=m2,
        touch_price_at_fill=touch,
        alpha=alpha,
        latency_cost=latency_cost,
        spread_cost=spread_cost,
        depth_slippage=depth_slippage,
        slippage_vs_mid=slippage_vs_mid,
        fee=fee,
        fee_rate=fee_rate,
        exit_cost=exit_cost,
        net_pnl=net,
        opportunity_cost=opportunity,
        settlement_price=settlement_price,
        settlement_pnl=settlement_pnl,
        decision_snapshot_id=decision_book.snapshot_id if decision_book else None,
        fill_snapshot_id=fill_book.snapshot_id if fill_book else None,
        mark_snapshot_id=mark_book.snapshot_id if mark_book else None,
    )


@dataclass
class ReplayedExecution:
    fill: SimulatedFill
    attribution: FillAttribution


def replay_intent(
    intent: OrderIntent,
    *,
    decision_time: datetime,
    book_at: BookAt,
    fee_rate: float,
    strategy: str | None = None,
    latencies: Sequence[float] = LATENCY_GRID,
    primary_latency: float = DEFAULT_LATENCY,
    horizon_seconds: float = DEFAULT_HORIZON,
    settlement_price: float | None = None,
) -> list[ReplayedExecution]:
    """Fill + attribute one intent at every latency in the sweep (plus the primary one)."""
    grid = sorted(set(latencies) | {primary_latency})
    decision_book = book_at(intent.token_id, decision_time)
    results: list[ReplayedExecution] = []
    for latency in grid:
        fill_time = decision_time + timedelta(seconds=latency)
        mark_time = decision_time + timedelta(seconds=max(horizon_seconds, latency))
        fill_book = book_at(intent.token_id, fill_time)
        mark_book = book_at(intent.token_id, mark_time)
        scenario = "primary" if latency == primary_latency else "sweep"
        fill = simulate_fill_from_book(
            intent, fill_book, latency_seconds=latency, simulated_at=fill_time, scenario=scenario
        )
        attribution = attribute_fill(
            intent=intent,
            fill=fill,
            decision_book=decision_book,
            fill_book=fill_book,
            mark_book=mark_book,
            fee_rate=fee_rate,
            strategy=strategy,
            settlement_price=settlement_price,
        )
        results.append(ReplayedExecution(fill, attribution))
    return results


class InMemoryBookHistory:
    """As-of lookup over snapshots held in memory (fixtures, sample data, tests)."""

    def __init__(self, snapshots: Sequence[OrderBookSnapshot]) -> None:
        self._by_token: dict[str, list[OrderBookSnapshot]] = {}
        for snapshot in sorted(snapshots, key=lambda item: item.observed_at):
            self._by_token.setdefault(snapshot.token_id, []).append(snapshot)
        self._times = {
            token: [item.observed_at for item in items] for token, items in self._by_token.items()
        }

    def __call__(self, token_id: str, at: datetime) -> OrderBookSnapshot | None:
        times = self._times.get(token_id)
        if not times:
            return None
        index = bisect.bisect_right(times, at) - 1
        return self._by_token[token_id][index] if index >= 0 else None


def clickhouse_book_at(store) -> BookAt:
    """As-of lookups backed by ClickHouse ``book_snapshots`` (local receipt time)."""

    def lookup(token_id: str, at: datetime) -> OrderBookSnapshot | None:
        return store.book_as_of(token_id, at)

    return lookup
