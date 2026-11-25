from datetime import datetime

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class OrderIntent(BaseModel):
    intent_id: str
    market_id: str
    token_id: str
    side: str
    price: float = Field(ge=0.0, le=1.0)
    size: float = Field(gt=0.0)
    mode: str = "paper"
    max_slippage_bps: int = 0
    evidence_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    strategy: str | None = None
    decision_time: datetime | None = None


class SimulatedFill(BaseModel):
    fill_id: str
    intent_id: str
    market_id: str
    token_id: str
    side: str
    status: str
    requested_price: float = Field(ge=0.0, le=1.0)
    requested_size: float = Field(gt=0.0)
    fill_price: float | None = Field(default=None, ge=0.0, le=1.0)
    filled_size: float = Field(default=0.0, ge=0.0)
    reason: str | None = None
    simulated_at: datetime = Field(default_factory=utc_now)
    latency_seconds: float | None = None
    snapshot_id: str | None = None
    scenario: str = "primary"


class FillAttribution(BaseModel):
    fill_id: str
    intent_id: str
    market_id: str
    token_id: str
    side: str
    status: str
    entry_price: float | None = Field(default=None, ge=0.0, le=1.0)
    mark_price: float | None = Field(default=None, ge=0.0, le=1.0)
    filled_size: float = Field(default=0.0, ge=0.0)
    mark_to_market_pnl: float | None = None
    basis: str
    # Richer decomposition (see hydra_replay.execution_model). All money fields are in USDC
    # for the filled size; costs are positive numbers that reduce PnL.
    scenario: str = "primary"
    strategy: str | None = None
    requested_size: float | None = None
    fill_ratio: float | None = None
    latency_seconds: float | None = None
    latency_bucket: str | None = None
    decision_mid: float | None = None
    fill_mid: float | None = None
    mark_mid: float | None = None
    touch_price_at_fill: float | None = None
    alpha: float | None = None
    latency_cost: float | None = None
    spread_cost: float | None = None
    depth_slippage: float | None = None
    slippage_vs_mid: float | None = None
    fee: float | None = None
    fee_rate: float | None = None
    exit_cost: float | None = None
    net_pnl: float | None = None
    opportunity_cost: float | None = None
    settlement_price: float | None = None
    settlement_pnl: float | None = None
    decision_snapshot_id: str | None = None
    fill_snapshot_id: str | None = None
    mark_snapshot_id: str | None = None
