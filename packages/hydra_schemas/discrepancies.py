from datetime import datetime

from pydantic import BaseModel, Field

from hydra_core.time import utc_now


class DiscrepancyLeg(BaseModel):
    market_id: str
    token_id: str
    outcome: str | None = None
    side: str
    best_price: float | None = None
    fill_price: float | None = None
    available_size: float = 0.0
    fee: float = 0.0


class Discrepancy(BaseModel):
    """A structural pricing inconsistency, evaluated at executable (size-adjusted) prices.

    ``gross_edge`` is per unit of basket size before fees; ``net_edge`` subtracts the taker
    fee curve. ``executable`` is only true when every leg has depth for ``size`` and the
    edge survives fees.
    """

    discrepancy_id: str
    kind: str
    event_id: str | None = None
    event_title: str | None = None
    market_ids: list[str] = Field(default_factory=list)
    legs: list[DiscrepancyLeg] = Field(default_factory=list)
    size: float = 0.0
    max_depth_size: float = 0.0
    basket_cost: float | None = None
    payout: float | None = None
    gross_edge: float
    fees_total: float = 0.0
    net_edge: float
    net_profit: float = 0.0
    fee_rate: float = 0.0
    executable: bool = False
    rule_risk_flags: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    observed_at: datetime = Field(default_factory=utc_now)
