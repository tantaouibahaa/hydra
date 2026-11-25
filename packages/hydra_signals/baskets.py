"""Structural basket scanner for grouped (neg-risk) events and binary complements.

All checks use executable, size-adjusted prices from the order book and subtract the
Polymarket taker fee curve per leg:

* ``neg_risk_yes_basket``: buy one YES of every outcome. Exactly one outcome resolves YES, so
  the basket pays 1. Edge when sum of YES asks < 1.
* ``neg_risk_no_basket``: buy one NO of every outcome. Exactly n - 1 NOs pay, so the basket
  pays n - 1. Edge when sum of NO asks < n - 1 (equivalently, sum of YES bids > 1 without
  needing YES inventory).
* ``neg_risk_sell_yes``: sum of YES bids > 1. Only realisable with existing YES inventory,
  so it is reported but never marked executable.
* ``binary_complement``: YES ask + NO ask < 1 in a single binary market.

Basket size is chosen by sweeping candidate sizes and keeping the most profitable one that
every leg can fill (depth cap). Rule-risk flags capture why a "riskless" basket may not be.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, Field

from hydra_core.time import utc_now
from hydra_risk.fees import market_fee_rate, taker_fee
from hydra_schemas.books import BookLevel, OrderBookSnapshot
from hydra_schemas.discrepancies import Discrepancy, DiscrepancyLeg
from hydra_schemas.markets import CanonicalMarket, MarketEvent
from hydra_schemas.rules import ParsedRule

DEFAULT_SIZES: tuple[float, ...] = (5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000)
# Flags that make a basket non-riskless regardless of price: an augmented (open-ended)
# outcome set may not be exhaustive, missing books mean a leg cannot be priced, and selling
# YES needs inventory Hydra does not hold.
BLOCKING_FLAGS = frozenset(
    {"augmented_outcome_set", "missing_books", "requires_yes_inventory", "fewer_than_two_outcomes"}
)


class BasketQuote(BaseModel):
    """Top-of-book basket pricing for one event, recorded every scan (even with no edge)."""

    quote_id: str
    event_id: str
    event_title: str
    observed_at: datetime = Field(default_factory=utc_now)
    legs: int
    priced_legs: int
    sum_yes_ask: float | None = None
    sum_yes_bid: float | None = None
    sum_no_ask: float | None = None
    yes_basket_edge: float | None = None
    no_basket_edge: float | None = None
    rule_risk_flags: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Leg:
    market: CanonicalMarket
    token_id: str
    outcome: str
    side: str
    book: OrderBookSnapshot | None
    fee_rate: float


def walk_book(levels: Sequence[BookLevel], size: float) -> float | None:
    """Average fill price for ``size`` walking ``levels`` best-first; None if too thin."""
    remaining = size
    notional = 0.0
    for level in levels:
        take = min(level.size, remaining)
        notional += take * level.price
        remaining -= take
        if remaining <= 1e-12:
            return notional / size
    return None


def _taking_levels(book: OrderBookSnapshot | None, side: str) -> list[BookLevel]:
    if book is None:
        return []
    if side == "buy":
        return sorted(book.asks, key=lambda level: level.price)
    return sorted(book.bids, key=lambda level: level.price, reverse=True)


def _depth(levels: Sequence[BookLevel]) -> float:
    return sum(level.size for level in levels)


@dataclass
class BasketEval:
    size: float
    fills: list[float | None]
    cost: float | None
    gross_edge: float | None
    fees: float
    net_profit: float | None

    @property
    def net_edge(self) -> float | None:
        return None if self.net_profit is None or self.size <= 0 else self.net_profit / self.size


def evaluate_basket(
    legs: Sequence[Leg], *, payout: float, size: float, direction: str = "buy"
) -> BasketEval:
    fills = [walk_book(_taking_levels(leg.book, leg.side), size) for leg in legs]
    if any(fill is None for fill in fills):
        return BasketEval(size, fills, None, None, 0.0, None)
    fees = sum(taker_fee(fill, size, leg.fee_rate) for fill, leg in zip(fills, legs, strict=True))
    total = sum(fills)
    if direction == "buy":
        gross_edge = payout - total
    else:
        gross_edge = total - payout
    return BasketEval(size, fills, total, gross_edge, fees, gross_edge * size - fees)


def best_basket(
    legs: Sequence[Leg],
    *,
    payout: float,
    sizes: Sequence[float] = DEFAULT_SIZES,
    direction: str = "buy",
) -> tuple[BasketEval, float]:
    """Most profitable fillable size (depth-capped). Returns (eval, max fillable size)."""
    max_depth = min((_depth(_taking_levels(leg.book, leg.side)) for leg in legs), default=0.0)
    candidates = [size for size in sizes if size <= max_depth]
    if not candidates:
        smallest = sizes[0] if sizes else 1.0
        return evaluate_basket(legs, payout=payout, size=smallest, direction=direction), max_depth
    evaluations = [
        evaluate_basket(legs, payout=payout, size=size, direction=direction) for size in candidates
    ]
    best = max(
        evaluations,
        key=lambda item: item.net_profit if item.net_profit is not None else float("-inf"),
    )
    if best.net_profit is not None and best.net_profit <= 0:
        # No profitable size: report the smallest size, where the edge is least diluted.
        best = evaluations[0]
    return best, max_depth


def _top(book: OrderBookSnapshot | None, side: str) -> float | None:
    levels = _taking_levels(book, side)
    return levels[0].price if levels else None


def _risk_flags(
    event: MarketEvent,
    active: list[CanonicalMarket],
    books: dict[str, OrderBookSnapshot],
    parsed_rules: dict[str, ParsedRule],
) -> list[str]:
    flags: list[str] = []
    if event.neg_risk_augmented:
        flags.append("augmented_outcome_set")
    if len(active) < len(event.markets):
        flags.append("closed_or_inactive_legs_excluded")
    if len(active) < 2:
        flags.append("fewer_than_two_outcomes")
    if any((market.group_key or "").strip().lower() in {"other", "others"} for market in active):
        flags.append("catch_all_other_outcome")
    end_dates = {market.end_time.date() for market in active if market.end_time}
    if len(end_dates) > 1:
        flags.append("leg_end_dates_differ")
    for market in active:
        rule = parsed_rules.get(market.market_id)
        if rule is not None and rule.requires_manual_review:
            flags.append("rules_need_manual_review")
            break
    for market in active:
        if any(
            books.get(token or "") is None for token in (market.yes_token_id, market.no_token_id)
        ):
            flags.append("missing_books")
            break
    return flags


def _discrepancy(
    *,
    kind: str,
    event: MarketEvent | None,
    legs: Sequence[Leg],
    evaluation: BasketEval,
    max_depth: float,
    payout: float,
    flags: list[str],
    evidence: list[str],
    observed_at: datetime,
    min_net_edge: float,
    executable_allowed: bool = True,
) -> Discrepancy:
    net_edge = evaluation.net_edge if evaluation.net_edge is not None else 0.0
    gross_edge = evaluation.gross_edge if evaluation.gross_edge is not None else 0.0
    leg_key = ",".join(sorted(leg.token_id for leg in legs))
    minute = observed_at.replace(second=0, microsecond=0).isoformat()
    discrepancy_id = str(
        uuid5(
            NAMESPACE_URL,
            f"discrepancy:{kind}:{hashlib.sha256(leg_key.encode()).hexdigest()}:{minute}",
        )
    )
    fee_rates = {leg.fee_rate for leg in legs}
    return Discrepancy(
        discrepancy_id=discrepancy_id,
        kind=kind,
        event_id=event.event_id if event else None,
        event_title=event.title if event else (legs[0].market.question if legs else None),
        market_ids=list(dict.fromkeys(leg.market.market_id for leg in legs)),
        legs=[
            DiscrepancyLeg(
                market_id=leg.market.market_id,
                token_id=leg.token_id,
                outcome=leg.outcome,
                side=leg.side,
                best_price=_top(leg.book, leg.side),
                fill_price=fill,
                available_size=_depth(_taking_levels(leg.book, leg.side)),
                fee=taker_fee(fill, evaluation.size, leg.fee_rate) if fill is not None else 0.0,
            )
            for leg, fill in zip(legs, evaluation.fills, strict=True)
        ],
        size=evaluation.size,
        max_depth_size=max_depth,
        basket_cost=evaluation.cost,
        payout=payout,
        gross_edge=gross_edge,
        fees_total=evaluation.fees,
        net_edge=net_edge,
        net_profit=evaluation.net_profit or 0.0,
        fee_rate=max(fee_rates) if fee_rates else 0.0,
        executable=bool(
            executable_allowed
            and evaluation.net_profit is not None
            and net_edge >= min_net_edge
            and evaluation.net_profit > 0
            and not BLOCKING_FLAGS.intersection(flags)
        ),
        rule_risk_flags=flags,
        evidence=evidence,
        observed_at=observed_at,
    )


def scan_neg_risk_event(
    event: MarketEvent,
    books: dict[str, OrderBookSnapshot],
    *,
    parsed_rules: dict[str, ParsedRule] | None = None,
    sizes: Sequence[float] = DEFAULT_SIZES,
    min_net_edge: float = 0.0,
    now: datetime | None = None,
) -> tuple[list[Discrepancy], BasketQuote]:
    now = now or datetime.now(UTC)
    parsed_rules = parsed_rules or {}
    active = [market for market in event.markets if market.tradable]
    flags = _risk_flags(event, active, books, parsed_rules)

    yes_legs = [
        Leg(
            m,
            m.yes_token_id,
            m.group_key or m.question,
            "buy",
            books.get(m.yes_token_id or ""),
            market_fee_rate(m),
        )
        for m in active
        if m.yes_token_id
    ]
    no_legs = [
        Leg(
            m,
            m.no_token_id,
            f"NO {m.group_key or m.question}",
            "buy",
            books.get(m.no_token_id or ""),
            market_fee_rate(m),
        )
        for m in active
        if m.no_token_id
    ]
    sell_yes_legs = [
        Leg(leg.market, leg.token_id, leg.outcome, "sell", leg.book, leg.fee_rate)
        for leg in yes_legs
    ]
    n = len(active)
    tops_yes_ask = [_top(leg.book, "buy") for leg in yes_legs]
    tops_yes_bid = [_top(leg.book, "sell") for leg in yes_legs]
    tops_no_ask = [_top(leg.book, "buy") for leg in no_legs]
    sum_yes_ask = sum(tops_yes_ask) if tops_yes_ask and None not in tops_yes_ask else None
    sum_yes_bid = sum(tops_yes_bid) if tops_yes_bid and None not in tops_yes_bid else None
    sum_no_ask = sum(tops_no_ask) if tops_no_ask and None not in tops_no_ask else None
    quote = BasketQuote(
        quote_id=str(uuid5(NAMESPACE_URL, f"basket:{event.event_id}:{now.isoformat()}")),
        event_id=event.event_id,
        event_title=event.title,
        observed_at=now,
        legs=n,
        priced_legs=sum(1 for price in tops_yes_ask if price is not None),
        sum_yes_ask=sum_yes_ask,
        sum_yes_bid=sum_yes_bid,
        sum_no_ask=sum_no_ask,
        yes_basket_edge=None if sum_yes_ask is None else 1 - sum_yes_ask,
        no_basket_edge=None if sum_no_ask is None else (n - 1) - sum_no_ask,
        rule_risk_flags=flags,
    )
    if n < 2:
        return [], quote

    found: list[Discrepancy] = []
    checks = (
        ("neg_risk_yes_basket", yes_legs, 1.0, "buy", sum_yes_ask, lambda s: 1 - s, True),
        (
            "neg_risk_no_basket",
            no_legs,
            float(n - 1),
            "buy",
            sum_no_ask,
            lambda s: (n - 1) - s,
            True,
        ),
        ("neg_risk_sell_yes", sell_yes_legs, 1.0, "sell", sum_yes_bid, lambda s: s - 1, False),
    )
    for kind, legs, payout, direction, top_sum, top_edge, executable_allowed in checks:
        if top_sum is None or top_edge(top_sum) <= 0:
            continue
        evaluation, max_depth = best_basket(legs, payout=payout, sizes=sizes, direction=direction)
        leg_flags = list(flags)
        if not executable_allowed:
            leg_flags.append("requires_yes_inventory")
        found.append(
            _discrepancy(
                kind=kind,
                event=event,
                legs=legs,
                evaluation=evaluation,
                max_depth=max_depth,
                payout=payout,
                flags=leg_flags,
                evidence=[
                    f"{n} tradable outcomes; top-of-book sum {top_sum:.4f} vs payout {payout:g}",
                    f"size {evaluation.size:g} (depth cap {max_depth:,.0f})",
                    f"fees {evaluation.fees:.4f} at taker rates "
                    f"{sorted({leg.fee_rate for leg in legs})}",
                ],
                observed_at=now,
                min_net_edge=min_net_edge,
                executable_allowed=executable_allowed,
            )
        )
    return found, quote


def scan_binary_complement(
    market: CanonicalMarket,
    books: dict[str, OrderBookSnapshot],
    *,
    sizes: Sequence[float] = DEFAULT_SIZES,
    min_net_edge: float = 0.0,
    now: datetime | None = None,
) -> list[Discrepancy]:
    now = now or datetime.now(UTC)
    yes_id, no_id = market.yes_token_id, market.no_token_id
    if not yes_id or not no_id:
        return []
    fee_rate = market_fee_rate(market)
    legs = [
        Leg(market, yes_id, "Yes", "buy", books.get(yes_id), fee_rate),
        Leg(market, no_id, "No", "buy", books.get(no_id), fee_rate),
    ]
    tops = [_top(leg.book, "buy") for leg in legs]
    if None in tops or 1 - sum(tops) <= 0:
        return []
    evaluation, max_depth = best_basket(legs, payout=1.0, sizes=sizes)
    return [
        _discrepancy(
            kind="binary_complement",
            event=None,
            legs=legs,
            evaluation=evaluation,
            max_depth=max_depth,
            payout=1.0,
            flags=[],
            evidence=[f"yes ask {tops[0]:.4f} + no ask {tops[1]:.4f} below 1.0000"],
            observed_at=now,
            min_net_edge=min_net_edge,
        )
    ]
