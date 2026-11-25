from datetime import UTC, datetime, timedelta

import pytest

from hydra_replay.execution_model import (
    InMemoryBookHistory,
    latency_bucket,
    replay_intent,
)
from hydra_schemas.books import BookLevel, OrderBookSnapshot
from hydra_schemas.execution import OrderIntent

T0 = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def book(seconds: float, bid: float, ask: float, ask_size: float = 100) -> OrderBookSnapshot:
    return OrderBookSnapshot(
        snapshot_id=f"s{seconds}",
        token_id="tok",
        observed_at=T0 + timedelta(seconds=seconds),
        bids=[BookLevel(price=bid, size=500), BookLevel(price=bid - 0.02, size=500)],
        asks=[BookLevel(price=ask, size=ask_size), BookLevel(price=ask + 0.02, size=500)],
    )


HISTORY = InMemoryBookHistory(
    [
        book(0, 0.48, 0.50),  # decision: mid 0.49
        book(0.5, 0.49, 0.51),  # by 1s the mid drifted up 0.01 (latency cost)
        book(20, 0.50, 0.52),
        book(200, 0.55, 0.57),  # alpha realised before the 5 minute mark
    ]
)


def intent(size: float = 50, price: float = 0.55) -> OrderIntent:
    return OrderIntent(
        intent_id="i1", market_id="m", token_id="tok", side="buy", price=price, size=size
    )


def by_latency(results):
    return {item.attribution.latency_seconds: item.attribution for item in results}


def test_decomposition_adds_up_to_net_pnl() -> None:
    results = replay_intent(intent(), decision_time=T0, book_at=HISTORY, fee_rate=0.05)
    primary = next(item.attribution for item in results if item.attribution.scenario == "primary")

    assert primary.latency_seconds == 1.0
    assert primary.status == "filled"
    assert primary.decision_mid == pytest.approx(0.49)
    assert primary.fill_mid == pytest.approx(0.50)
    assert primary.entry_price == pytest.approx(0.51)
    assert primary.latency_cost == pytest.approx(0.5)  # 0.01 * 50
    assert primary.spread_cost == pytest.approx(0.5)
    assert primary.depth_slippage == pytest.approx(0.0)
    assert primary.alpha == pytest.approx(3.5)  # (0.56 - 0.49) * 50
    rebuilt = (
        primary.alpha
        - primary.latency_cost
        - primary.spread_cost
        - primary.depth_slippage
        - primary.exit_cost
        - primary.fee
    )
    assert rebuilt == pytest.approx(primary.net_pnl)
    assert primary.net_pnl == pytest.approx((0.55 - 0.51) * 50 - primary.fee)


def test_latency_sweep_costs_grow_with_delay() -> None:
    results = by_latency(replay_intent(intent(), decision_time=T0, book_at=HISTORY, fee_rate=0.0))

    assert set(results) == {0.0, 1.0, 5.0, 30.0, 300.0}
    assert results[0.0].latency_cost == 0
    assert results[30.0].latency_cost > results[1.0].latency_cost
    assert results[0.0].net_pnl > results[30.0].net_pnl
    assert results[300.0].alpha == results[300.0].latency_cost  # all alpha lost to delay


def test_partial_fill_and_opportunity_cost() -> None:
    history = InMemoryBookHistory([book(0, 0.48, 0.50, ask_size=10), book(200, 0.55, 0.57)])

    results = by_latency(
        replay_intent(intent(price=0.50), decision_time=T0, book_at=history, fee_rate=0.05)
    )

    partial = results[1.0]
    assert partial.status == "partial"
    assert partial.filled_size == 10
    assert partial.fill_ratio == pytest.approx(0.2)
    assert partial.opportunity_cost == pytest.approx((0.56 - 0.49) * 40)


def test_missed_fill_when_no_book() -> None:
    results = replay_intent(
        intent(), decision_time=T0, book_at=InMemoryBookHistory([]), fee_rate=0.05
    )

    assert {item.fill.status for item in results} == {"missed"}
    assert all(item.attribution.net_pnl == 0 for item in results)


def test_settlement_pnl_for_resolved_market() -> None:
    results = replay_intent(
        intent(), decision_time=T0, book_at=HISTORY, fee_rate=0.05, settlement_price=1.0
    )
    primary = next(item.attribution for item in results if item.attribution.scenario == "primary")

    assert primary.settlement_pnl == pytest.approx((1.0 - 0.51) * 50 - primary.fee)


def test_latency_bucket_labels() -> None:
    assert [latency_bucket(value) for value in (0, 1, 5, 30, 300)] == [
        "0s",
        "1s",
        "5s",
        "30s",
        "5m",
    ]
