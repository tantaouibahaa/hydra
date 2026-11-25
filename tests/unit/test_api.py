from fastapi.testclient import TestClient

from hydra_api.main import app, get_clickhouse, get_store
from hydra_signals.baskets import scan_neg_risk_event
from hydra_storage.local_metadata import LocalMetadataStore
from tests.unit.test_basket_scanner import EVENT, NOW, _books
from tests.unit.test_pipeline import test_single_cycle_runs_every_stage as run_pipeline_cycle


def _client(store) -> TestClient:
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_clickhouse] = lambda: None
    return TestClient(app)


def test_health_reports_paper_mode(tmp_path) -> None:
    response = _client(LocalMetadataStore(tmp_path)).get("/health")

    assert response.json()["mode"] == "paper-only"


def test_discrepancies_endpoint_filters_executable(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    found, _ = scan_neg_risk_event(EVENT, _books([0.01, 0.01, 0.04, 0.90, 0.02]), now=NOW)
    for item in found:
        store.save_discrepancy(item)
    client = _client(store)

    everything = client.get("/discrepancies").json()
    executable = client.get("/discrepancies", params={"executable_only": True}).json()

    assert len(everything) == len(found)
    assert executable and all(row["executable"] for row in executable)


def test_markets_replay_and_performance_after_a_pipeline_cycle(tmp_path, monkeypatch) -> None:
    run_pipeline_cycle(tmp_path, monkeypatch)
    store = LocalMetadataStore(tmp_path / "meta")
    client = _client(store)

    markets = client.get("/markets").json()
    assert markets[0]["market_id"] == "policy-market-1"
    assert markets[0]["yes_best_ask"] == 0.42

    replays = client.get("/replays").json()
    replay = client.get(f"/replay/{replays[0]['replay_id']}").json()
    assert replay["paper_intents"]
    assert replay["attributions"]
    assert client.get("/replay/missing").status_code == 404

    performance = client.get("/performance").json()
    assert performance["mode"] == "paper"
    assert {row["strategy"] for row in performance["strategies"]} >= {"neg_risk_basket"}
    assert {row["latency_bucket"] for row in performance["latency_sweep"]} >= {"0s", "5m"}
    app.dependency_overrides.clear()
