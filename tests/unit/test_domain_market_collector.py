from pathlib import Path

from hydra_core.config import get_settings
from hydra_storage.local_metadata import LocalMetadataStore

from services.collectors.domain_markets import collect_domain_markets


def test_collect_domain_markets_from_fixture(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HYDRA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("HYDRA_RAW_PAYLOAD_DIR", str(tmp_path / "raw"))
    get_settings.cache_clear()

    candidates = collect_domain_markets(
        domain_id="policy_regulatory_business",
        limit=10,
        fixture=Path("tests/fixtures/polymarket/domain_markets.json"),
        metadata_backend="local",
    )

    assert [candidate.market_id for candidate in candidates] == ["policy-market-1"]
    assert (tmp_path / "data" / "metadata" / "domain_market_candidates.jsonl").exists()
    store = LocalMetadataStore(tmp_path / "data" / "metadata")
    assert [candidate.market_id for candidate in store.list_domain_market_candidates()] == [
        "policy-market-1"
    ]
    get_settings.cache_clear()
