"""Read-only API over Hydra's stores. There are no order-entry endpoints."""

from functools import lru_cache
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query

from hydra_core.config import get_settings
from hydra_replay.performance import summarize_strategy_performance
from hydra_storage.metadata import MetadataStore

app = FastAPI(
    title="Hydra API",
    version="0.2.0",
    description="Polymarket market intelligence and paper-trading research. Read-only.",
)


@lru_cache
def _default_store() -> MetadataStore:
    from hydra_storage.factory import open_metadata_store

    return open_metadata_store()


def get_store() -> MetadataStore:
    return _default_store()


def get_clickhouse():
    from hydra_storage.factory import open_clickhouse

    try:
        store = open_clickhouse()
        store.ping()
        return store
    except Exception:  # noqa: BLE001 - replay degrades to metadata-only states
        return None


@app.get("/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "environment": settings.env, "mode": "paper-only"}


@app.get("/markets")
def markets(
    domain_id: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    store: MetadataStore = Depends(get_store),
) -> list[dict[str, Any]]:
    latest_state: dict[str, Any] = {}
    for state in store.list_executable_market_states():
        current = latest_state.get(state.token_id)
        if current is None or state.observed_at >= current.observed_at:
            latest_state[state.token_id] = state
    rules = {rule.market_id: rule for rule in store.list_parsed_rules()}
    candidates = [
        candidate
        for candidate in store.list_domain_market_candidates()
        if domain_id is None or candidate.domain_id == domain_id
    ]
    candidates.sort(key=lambda candidate: candidate.score, reverse=True)
    result = []
    for candidate in candidates[:limit]:
        market = candidate.market
        yes = latest_state.get(market.yes_token_id or "")
        rule = rules.get(market.market_id)
        result.append(
            {
                "market_id": market.market_id,
                "question": market.question,
                "domain_id": candidate.domain_id,
                "domain_score": candidate.score,
                "matched_keywords": candidate.matched_keywords,
                "token_ids": market.token_ids,
                "end_time": market.end_time,
                "neg_risk": market.negative_risk,
                "yes_best_bid": yes.best_bid if yes else None,
                "yes_best_ask": yes.best_ask if yes else None,
                "yes_spread": yes.spread if yes else None,
                "state_observed_at": yes.observed_at if yes else None,
                "rule_primary_source": rule.primary_source if rule else None,
                "rule_needs_review": rule.requires_manual_review if rule else None,
            }
        )
    return result


@app.get("/discrepancies")
def discrepancies(
    executable_only: bool = False,
    kind: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
    store: MetadataStore = Depends(get_store),
) -> list[dict[str, Any]]:
    rows = [
        item
        for item in store.list_discrepancies()
        if (not executable_only or item.executable) and (kind is None or item.kind == kind)
    ]
    rows.sort(key=lambda item: item.observed_at, reverse=True)
    return [item.model_dump(mode="json") for item in rows[:limit]]


@app.get("/replay/{replay_id}")
def replay(
    replay_id: str,
    store: MetadataStore = Depends(get_store),
    clickhouse=Depends(get_clickhouse),
) -> dict[str, Any]:
    window = store.get_record("replay_windows", replay_id)
    if window is None:
        raise HTTPException(status_code=404, detail="replay window not found")
    payload = window.model_dump(mode="json")
    intent_ids = {intent.intent_id for intent in window.paper_intents}
    payload["attributions"] = [
        item.model_dump(mode="json")
        for item in store.list_fill_attributions()
        if item.intent_id in intent_ids
    ]
    payload["book_series"] = []
    if clickhouse is not None and window.paper_intents and window.opened_at:
        from datetime import timedelta

        intent = window.paper_intents[0]
        anchor = intent.decision_time or intent.created_at
        payload["book_series"] = clickhouse.book_series(
            intent.token_id, anchor - timedelta(minutes=10), anchor + timedelta(minutes=10)
        )
    return payload


@app.get("/replays")
def replays(
    limit: int = Query(50, ge=1, le=500), store: MetadataStore = Depends(get_store)
) -> list[dict[str, Any]]:
    windows = sorted(
        store.list_replay_windows(),
        key=lambda window: window.opened_at.isoformat() if window.opened_at else "",
        reverse=True,
    )
    return [
        {
            "replay_id": window.replay_id,
            "market_id": window.market_id,
            "opened_at": window.opened_at,
            "closed_at": window.closed_at,
            "source_events": len(window.source_events),
            "snapshot_ids": len(window.snapshot_ids),
            "paper_intents": len(window.paper_intents),
        }
        for window in windows[:limit]
    ]


@app.get("/performance")
def performance(
    market_id: str | None = None, store: MetadataStore = Depends(get_store)
) -> dict[str, Any]:
    from hydra_report.data import latency_table

    attributions = store.list_fill_attributions()
    summaries = summarize_strategy_performance(
        signals=store.list_signals(),
        intents=store.list_order_intents(),
        fills=store.list_simulated_fills(),
        attributions=attributions,
        market_id=market_id,
    )
    return {
        "mode": "paper",
        "strategies": [summary.model_dump(mode="json") for summary in summaries],
        "latency_sweep": [row.model_dump(mode="json") for row in latency_table(attributions)],
    }
