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
