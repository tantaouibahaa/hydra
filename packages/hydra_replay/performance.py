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
    # Latency-sweep scenarios are diagnostics; strategy PnL uses the primary execution only.
    fill_by_intent_id = {fill.intent_id: fill for fill in fills if fill.scenario == "primary"}
    attribution_by_intent_id = {
        item.intent_id: item for item in attributions if item.scenario == "primary"
    }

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
        partial_count = 0
        missed_count = 0
        marked_count = 0
        components = dict.fromkeys(
            (
                "alpha",
                "latency_cost",
                "spread_cost",
                "depth_slippage",
                "fee",
                "exit_cost",
                "net_pnl",
                "opportunity_cost",
            ),
            0.0,
        )
        settlement: float | None = None

        for intent in strategy_intents:
            fill = fill_by_intent_id.get(intent.intent_id)
            attribution = attribution_by_intent_id.get(intent.intent_id)
            if fill and fill.status == "filled":
                filled_count += 1
                filled_size += fill.filled_size
            elif fill and fill.status == "partial":
                partial_count += 1
                filled_size += fill.filled_size
            elif fill and fill.status == "missed":
                missed_count += 1
            elif fill and fill.status == "rejected":
                rejected_count += 1
            if attribution is not None:
                if attribution.net_pnl is not None:
                    marked_count += 1
                for name in components:
                    value = getattr(attribution, name)
                    if value is not None:
                        components[name] += value
                if attribution.settlement_pnl is not None:
                    settlement = (settlement or 0.0) + attribution.settlement_pnl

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
                partial_count=partial_count,
                missed_count=missed_count,
                marked_count=marked_count,
                alpha=components["alpha"],
                latency_cost=components["latency_cost"],
                spread_cost=components["spread_cost"],
                depth_slippage=components["depth_slippage"],
                fees=components["fee"],
                exit_cost=components["exit_cost"],
                net_pnl=components["net_pnl"],
                opportunity_cost=components["opportunity_cost"],
                settlement_pnl=settlement,
            )
        )

    return sorted(summaries, key=lambda summary: summary.strategy)


def _strategy_for_intent(
    intent: OrderIntent,
    signal_by_id: dict[str, MarketSignal],
) -> str:
    if intent.strategy:
        return intent.strategy
    for evidence_id in intent.evidence_ids:
        signal = signal_by_id.get(evidence_id)
        if signal:
            return signal.strategy
    return "unknown"
