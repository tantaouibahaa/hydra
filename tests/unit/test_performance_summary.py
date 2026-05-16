from hydra_execution.intents import create_paper_order_intent
from hydra_replay.performance import summarize_strategy_performance
from hydra_schemas.execution import FillAttribution, SimulatedFill
from hydra_schemas.signals import MarketSignal


def test_summarize_strategy_performance_groups_by_signal_strategy() -> None:
    signal = MarketSignal(
        signal_id="signal-1",
        strategy="source_reaction",
        market_id="market-1",
    )
    intent = create_paper_order_intent(
        signal=signal,
        token_id="token-1",
        side="buy",
        price=0.60,
        size=10,
    )
    fill = SimulatedFill(
        fill_id="fill-1",
        intent_id=intent.intent_id,
        market_id="market-1",
        token_id="token-1",
        side="buy",
        status="filled",
        requested_price=0.60,
        requested_size=10,
        fill_price=0.58,
        filled_size=10,
    )
    attribution = FillAttribution(
        fill_id="fill-1",
        intent_id=intent.intent_id,
        market_id="market-1",
        token_id="token-1",
        side="buy",
        status="filled",
        entry_price=0.58,
        mark_price=0.62,
        filled_size=10,
        mark_to_market_pnl=0.4,
        basis="exit_at_size_adjusted_bid",
    )

    summaries = summarize_strategy_performance(
        signals=[signal],
        intents=[intent],
        fills=[fill],
        attributions=[attribution],
    )

    assert len(summaries) == 1
    assert summaries[0].strategy == "source_reaction"
    assert summaries[0].total_intents == 1
    assert summaries[0].filled_count == 1
    assert summaries[0].filled_size == 10
    assert summaries[0].realized_mark_to_market_pnl == 0.4
    assert summaries[0].average_entry_price == 0.58
    assert summaries[0].average_mark_price == 0.62
