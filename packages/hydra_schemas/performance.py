from pydantic import BaseModel, Field


class StrategyPerformanceSummary(BaseModel):
    strategy: str
    market_id: str | None = None
    total_intents: int = 0
    filled_count: int = 0
    rejected_count: int = 0
    filled_size: float = Field(default=0.0, ge=0.0)
    realized_mark_to_market_pnl: float = 0.0
    average_entry_price: float | None = None
    average_mark_price: float | None = None
    partial_count: int = 0
    missed_count: int = 0
    marked_count: int = 0
    alpha: float = 0.0
    latency_cost: float = 0.0
    spread_cost: float = 0.0
    depth_slippage: float = 0.0
    fees: float = 0.0
    exit_cost: float = 0.0
    net_pnl: float = 0.0
    opportunity_cost: float = 0.0
    settlement_pnl: float | None = None
