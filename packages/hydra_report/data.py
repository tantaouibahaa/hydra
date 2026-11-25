"""Assemble the report dataset from live stores, or load the committed sample."""

import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from hydra_core.config import get_settings
from hydra_replay.performance import summarize_strategy_performance
from hydra_schemas.discrepancies import Discrepancy
from hydra_schemas.performance import StrategyPerformanceSummary
from hydra_signals.baskets import BasketQuote

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAMPLE_DIR = REPO_ROOT / "sample_data"
SAMPLE_FILE = "report_dataset.json"
WATERFALL_STEPS = (
    ("alpha", "Signal alpha (mid move)", 1),
    ("latency_cost", "Latency drift", -1),
    ("spread_cost", "Half spread", -1),
    ("depth_slippage", "Depth slippage", -1),
    ("fees", "Taker fees", -1),
    ("exit_cost", "Exit spread", -1),
)


class SeriesPoint(BaseModel):
    t: datetime
    best_bid: float | None = None
    best_ask: float | None = None
    mid: float | None = None
    spread: float | None = None


class ReplayView(BaseModel):
    replay_id: str
    market_id: str
    question: str
    token_id: str
    strategy: str | None = None
    decision_time: datetime
    source_title: str | None = None
    source_url: str | None = None
    source_time: datetime | None = None
    side: str | None = None
    paper_price: float | None = None
    net_pnl: float | None = None
    snapshot_ids: list[str] = Field(default_factory=list)
    series: list[SeriesPoint] = Field(default_factory=list)


class LatencyRow(BaseModel):
    strategy: str
    latency_seconds: float
    latency_bucket: str
    intents: int
    filled: int
    partial: int
    missed: int
    net_pnl: float
    slippage_vs_mid: float
    latency_cost: float


class ReportDataset(BaseModel):
    generated_at: datetime
    source: str
    domain_id: str | None = None
    run: dict[str, Any] = Field(default_factory=dict)
    metadata_counts: dict[str, int] = Field(default_factory=dict)
    clickhouse_counts: dict[str, Any] = Field(default_factory=dict)
    discrepancies: list[Discrepancy] = Field(default_factory=list)
    basket_quotes: list[BasketQuote] = Field(default_factory=list)
    replays: list[ReplayView] = Field(default_factory=list)
    latency: list[LatencyRow] = Field(default_factory=list)
    performance: list[StrategyPerformanceSummary] = Field(default_factory=list)
    waterfall: dict[str, float] = Field(default_factory=dict)
    markets: list[dict[str, Any]] = Field(default_factory=list)


def latency_table(attributions) -> list[LatencyRow]:
    groups: dict[tuple[str, float], list] = defaultdict(list)
    for item in attributions:
        if item.latency_seconds is None:
            continue
        groups[(item.strategy or "unknown", item.latency_seconds)].append(item)
    rows = []
    for (strategy, latency), items in sorted(groups.items()):
        rows.append(
            LatencyRow(
                strategy=strategy,
                latency_seconds=latency,
                latency_bucket=items[0].latency_bucket or f"{latency:g}s",
                intents=len(items),
                filled=sum(1 for item in items if item.status == "filled"),
                partial=sum(1 for item in items if item.status == "partial"),
                missed=sum(1 for item in items if item.status == "missed"),
                net_pnl=sum(item.net_pnl or 0.0 for item in items),
                slippage_vs_mid=sum(item.slippage_vs_mid or 0.0 for item in items),
                latency_cost=sum(item.latency_cost or 0.0 for item in items),
            )
        )
    return rows


def waterfall_totals(performance: list[StrategyPerformanceSummary]) -> dict[str, float]:
    totals = {key: sum(getattr(row, key) for row in performance) for key, _, _ in WATERFALL_STEPS}
    totals["net_pnl"] = sum(row.net_pnl for row in performance)
    return totals


def _series_from_clickhouse(clickhouse, token_id: str, anchor: datetime) -> list[SeriesPoint]:
    rows = clickhouse.book_series(
        token_id, anchor - timedelta(minutes=10), anchor + timedelta(minutes=10)
    )
    points = [
        SeriesPoint(
            t=datetime.fromisoformat(row["received_at"]).replace(tzinfo=UTC),
            best_bid=row.get("best_bid"),
            best_ask=row.get("best_ask"),
            mid=row.get("mid"),
            spread=row.get("spread"),
        )
        for row in rows
    ]
    return _thin(points, 400)


def _thin(points: list, limit: int) -> list:
    if len(points) <= limit:
        return points
    step = len(points) / limit
    return [points[int(index * step)] for index in range(limit)]


def load_live_dataset(
    *,
    max_discrepancies: int = 60,
    max_replays: int = 6,
    store=None,
    use_clickhouse: bool = True,
) -> ReportDataset:
    from hydra_storage.factory import open_clickhouse, open_metadata_store

    store = store or open_metadata_store()
    clickhouse, clickhouse_counts = None, {}
    if use_clickhouse:
        try:
            clickhouse = open_clickhouse()
            clickhouse_counts = clickhouse.table_counts()
            clickhouse_counts.update(clickhouse.stream_coverage())
        except Exception as exc:  # noqa: BLE001 - report still renders from metadata alone
            clickhouse, clickhouse_counts = None, {"error": str(exc)}

    attributions = store.list_fill_attributions()
    intents = {intent.intent_id: intent for intent in store.list_order_intents()}
    performance = summarize_strategy_performance(
        signals=store.list_signals(),
        intents=list(intents.values()),
        fills=store.list_simulated_fills(),
        attributions=attributions,
    )
    primary = {a.intent_id: a for a in attributions if a.scenario == "primary"}
    markets = {market.market_id: market for market in store.list_canonical_markets()}
    sources = {event.source_event_id: event for event in store.list_source_events()}

    replays: list[ReplayView] = []
    windows = sorted(
        store.list_replay_windows(),
        key=lambda window: (
            bool(window.source_events),
            abs(primary.get(window.paper_intents[0].intent_id).net_pnl or 0.0)
            if window.paper_intents and window.paper_intents[0].intent_id in primary
            else 0.0,
        ),
        reverse=True,
    )
    seen_markets: set[str] = set()
    for window in windows:
        if len(replays) >= max_replays or not window.paper_intents:
            continue
        if window.market_id in seen_markets:
            continue
        intent = window.paper_intents[0]
        decision = intent.decision_time or intent.created_at
        source = sources.get(window.anchor_source_event_id or "")
        series = (
            _series_from_clickhouse(clickhouse, intent.token_id, decision) if clickhouse else []
        )
        if not series:
            series = [
                SeriesPoint(
                    t=state.observed_at,
                    best_bid=state.best_bid,
                    best_ask=state.best_ask,
                    mid=state.synthetic_midpoint,
                    spread=state.spread,
                )
                for state in window.market_states
            ]
        market = markets.get(window.market_id)
        attribution = primary.get(intent.intent_id)
        seen_markets.add(window.market_id)
        replays.append(
            ReplayView(
                replay_id=window.replay_id,
                market_id=window.market_id,
                question=market.question if market else window.market_id,
                token_id=intent.token_id,
                strategy=intent.strategy,
                decision_time=decision,
                source_title=source.title if source else None,
                source_url=source.source_url if source else None,
                source_time=(source.observed_at or source.received_at) if source else None,
                side=intent.side,
                paper_price=intent.price,
                net_pnl=attribution.net_pnl if attribution else None,
                snapshot_ids=window.snapshot_ids,
                series=series,
            )
        )

    discrepancies = sorted(
        store.list_discrepancies(), key=lambda item: item.observed_at, reverse=True
    )
    latest_per_kind: dict[tuple, Discrepancy] = {}
    for item in discrepancies:
        latest_per_kind.setdefault((item.event_id, item.kind), item)
    candidates = store.list_domain_market_candidates()
    run_summary = _latest_run_summary()
    return ReportDataset(
        generated_at=datetime.now(UTC),
        source="live",
        domain_id=run_summary.get("domain_id") or (candidates[0].domain_id if candidates else None),
        run=run_summary,
        metadata_counts=store.count_records(),
        clickhouse_counts=clickhouse_counts,
        discrepancies=sorted(
            latest_per_kind.values(), key=lambda item: item.net_edge, reverse=True
        )[:max_discrepancies],
        basket_quotes=_thin_quotes(store.list_basket_quotes()),
        replays=replays,
        latency=latency_table(attributions),
        performance=performance,
        waterfall=waterfall_totals(performance),
        markets=[
            {
                "market_id": candidate.market_id,
                "question": candidate.market.question,
                "score": candidate.score,
                "matched": candidate.matched_keywords[:5],
            }
            for candidate in sorted(candidates, key=lambda c: c.score, reverse=True)[:25]
        ],
    )


def _thin_quotes(quotes: list[BasketQuote], per_event: int = 120) -> list[BasketQuote]:
    by_event: dict[str, list[BasketQuote]] = defaultdict(list)
    for quote in sorted(quotes, key=lambda item: item.observed_at):
        by_event[quote.event_id].append(quote)
    thinned: list[BasketQuote] = []
    for items in by_event.values():
        thinned.extend(_thin(items, per_event))
    return thinned


def _latest_run_summary() -> dict[str, Any]:
    runs = sorted((Path(get_settings().data_dir) / "runs").glob("*.json"))
    if not runs:
        return {}
    summary = json.loads(runs[-1].read_text())
    summary.pop("cycles", None)
    return summary


def export_sample_dataset(out: Path | None = None, *, max_replays: int = 6) -> Path:
    dataset = load_live_dataset(max_replays=max_replays)
    dataset.source = "sample"
    out_dir = Path(out) if out else DEFAULT_SAMPLE_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / SAMPLE_FILE
    path.write_text(dataset.model_dump_json(indent=1) + "\n")
    return path


def load_sample_dataset(directory: Path | None = None) -> ReportDataset:
    path = Path(directory or DEFAULT_SAMPLE_DIR) / SAMPLE_FILE
    return ReportDataset.model_validate_json(path.read_text())
