"""End-to-end pipeline cycle with fake Gamma/CLOB clients and in-memory book history."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hydra_core.config import get_settings
from hydra_replay.execution_model import InMemoryBookHistory
from hydra_schemas.books import BookLevel, OrderBookSnapshot
from hydra_schemas.sources import SourceEvent
from hydra_storage.local_metadata import LocalMetadataStore
from services.pipeline import Pipeline, PipelineConfig

MARKETS = json.loads(Path("tests/fixtures/polymarket/domain_markets.json").read_text())
EVENT = json.loads(Path("tests/fixtures/polymarket/neg_risk_event.json").read_text())
EVENT_TOKENS = [token for m in EVENT["markets"] for token in json.loads(m["clobTokenIds"])]
# Underpriced YES basket (sum of asks 0.98) so the scanner emits a paper basket.
YES_ASKS = [0.01, 0.01, 0.04, 0.90, 0.02]


class FakeGamma:
    def list_markets(self, **kwargs):
        return MARKETS if kwargs.get("offset", 0) == 0 else []

    def iter_events(self, **kwargs):
        yield EVENT


def _book(token: str, bid: float, ask: float, at: datetime) -> dict:
    return {
        "asset_id": token,
        "timestamp": str(int(at.timestamp() * 1000)),
        "bids": [{"price": str(bid), "size": "500"}],
        "asks": [{"price": str(ask), "size": "500"}],
    }


class FakeClob:
    def __init__(self) -> None:
        now = datetime.now(UTC)
        self.books = {
            "policy-yes": _book("policy-yes", 0.40, 0.42, now),
            "policy-no": _book("policy-no", 0.58, 0.60, now),
        }
        for index, market in enumerate(EVENT["markets"]):
            yes, no = json.loads(market["clobTokenIds"])
            ask = YES_ASKS[index]
            self.books[yes] = _book(yes, round(ask - 0.01, 3), ask, now)
            self.books[no] = _book(no, round(1 - ask, 3), round(1 - ask + 0.01, 3), now)

    def get_books(self, token_ids):
        return [self.books[token] for token in token_ids if token in self.books]


def _history() -> InMemoryBookHistory:
    start = datetime.now(UTC) - timedelta(minutes=10)
    snapshots = []
    for token in ["policy-yes", *EVENT_TOKENS]:
        for minute, drift in ((0, 0.0), (20, 0.02)):
            base = 0.41 if token == "policy-yes" else 0.5
            snapshots.append(
                OrderBookSnapshot(
                    snapshot_id=f"{token}-{minute}",
                    token_id=token,
                    observed_at=start + timedelta(minutes=minute),
                    bids=[BookLevel(price=base - 0.01 + drift, size=500)],
                    asks=[BookLevel(price=base + 0.01 + drift, size=500)],
                )
            )
    return InMemoryBookHistory(snapshots)


def test_single_cycle_runs_every_stage(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HYDRA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("HYDRA_RAW_PAYLOAD_DIR", str(tmp_path / "raw"))
    get_settings.cache_clear()
    source = SourceEvent(
        source_event_id="sec-1",
        source="sec_press_releases",
        source_type="html_item",
        source_url="https://www.sec.gov/newsroom/press-releases/2026-1-approves-example-etf",
        title="SEC approves Example ETF listing",
        text="The SEC approved the Example ETF.",
    )

    def fake_sources(*, domain_id, metadata_store, **kwargs):
        metadata_store.save_source_event(source)
        return [source]

    monkeypatch.setattr("services.pipeline.collect_domain_source_events", fake_sources)
    store = LocalMetadataStore(tmp_path / "meta")
    pipeline = Pipeline(
        PipelineConfig(stream=False, use_clickhouse=False, min_link_score=0.1, horizon_seconds=60),
        store=store,
        gamma=FakeGamma(),
        clob=FakeClob(),
        book_at=_history(),
    )

    summary = pipeline.run()
    cycle = summary["cycles"][0]

    assert cycle["errors"] == []
    assert cycle["candidates"] == 1  # the NBA market is excluded by the domain filter
    assert cycle["parsed_rules"] == 1
    assert cycle["new_links"] == 1
    assert cycle["executable_discrepancies"] >= 1
    assert cycle["new_intents"] >= 2
    counts = summary["metadata_counts"]
    assert counts["order_intents"] == counts["replay_windows"] or counts["replay_windows"] > 0
    primary = [a for a in store.list_fill_attributions() if a.scenario == "primary"]
    strategies = {a.strategy for a in primary}
    assert strategies == {"source_reaction", "neg_risk_basket"}
    assert all(a.latency_bucket == "1s" for a in primary)
    sweep = [a for a in store.list_fill_attributions() if a.scenario == "sweep"]
    assert {a.latency_bucket for a in sweep} == {"0s", "5s", "30s", "5m"}
    assert store.list_basket_quotes()[0].legs == 5
    assert store.list_replay_windows()[0].snapshot_ids
    # Re-running the same cycle does not duplicate anything.
    pipeline.run_cycle(1, refresh=True, final=True)
    assert store.count_records()["order_intents"] == counts["order_intents"]
    get_settings.cache_clear()
