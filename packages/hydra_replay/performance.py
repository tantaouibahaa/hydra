from collections import defaultdict

from hydra_schemas.execution import FillAttribution, OrderIntent, SimulatedFill
from hydra_schemas.performance import StrategyPerformanceSummary
from hydra_schemas.signals import MarketSignal


def summarize_strategy_performance(
    *,
    signals: list[MarketSignal],
    intents: list[OrderIntent],
    fills: list[SimulatedFill],
    attributions: list[FillAttribution],
    market_id: str | None = None,
) -> list[StrategyPerformanceSummary]:
    signal_by_id = {signal.signal_id: signal for signal in signals}
    intent_by_id = {intent.intent_id: intent for intent in intents}
    fill_by_intent_id = {fill.intent_id: fill for fill in fills}
    attribution_by_intent_id = {item.intent_id: item for item in attributions}

    grouped_intents: dict[str, list[OrderIntent]] = defaultdict(list)
    for intent in intents:
        if market_id and intent.market_id != market_id:
            continue
        grouped_intents[_strategy_for_intent(intent, signal_by_id)].append(intent)

    summaries: list[StrategyPerformanceSummary] = []
    for strategy, strategy_intents in grouped_intents.items():
        filled_count = 0
        rejected_count = 0
        filled_size = 0.0
        pnl = 0.0
        entry_notional = 0.0
        mark_notional = 0.0
        marked_size = 0.0

        for intent in strategy_intents:
            fill = fill_by_intent_id.get(intent.intent_id)
            attribution = attribution_by_intent_id.get(intent.intent_id)
            if fill and fill.status == "filled":
                filled_count += 1
                filled_size += fill.filled_size
            elif fill and fill.status == "rejected":
                rejected_count += 1

            if attribution and attribution.mark_to_market_pnl is not None:
                pnl += attribution.mark_to_market_pnl
                if attribution.entry_price is not None:
                    entry_notional += attribution.entry_price * attribution.filled_size
                if attribution.mark_price is not None:
                    mark_notional += attribution.mark_price * attribution.filled_size
                marked_size += attribution.filled_size

        summaries.append(
            StrategyPerformanceSummary(
                strategy=strategy,
                market_id=market_id,
                total_intents=len(strategy_intents),
                filled_count=filled_count,
                rejected_count=rejected_count,
                filled_size=filled_size,
                realized_mark_to_market_pnl=pnl,
                average_entry_price=entry_notional / marked_size if marked_size else None,
                average_mark_price=mark_notional / marked_size if marked_size else None,
            )
        )

    return sorted(summaries, key=lambda summary: summary.strategy)


def _strategy_for_intent(
    intent: OrderIntent,
    signal_by_id: dict[str, MarketSignal],
) -> str:
    for evidence_id in intent.evidence_ids:
        signal = signal_by_id.get(evidence_id)
        if signal:
            return signal.strategy
    return "unknown"
