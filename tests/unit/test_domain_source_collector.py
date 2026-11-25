from pathlib import Path

from hydra_core.config import get_settings
from hydra_storage.local_metadata import LocalMetadataStore

from services.collectors.domain_source_events import collect_domain_source_events


def test_collect_domain_source_events_from_configured_source_fixture(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HYDRA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("HYDRA_RAW_PAYLOAD_DIR", str(tmp_path / "raw"))
    get_settings.cache_clear()

    events = collect_domain_source_events(
        domain_id="policy_regulatory_business",
        source_id="sec_press_releases",
        fixture=Path("tests/fixtures/sources/regulator_release.html"),
        metadata_backend="local",
    )

    assert len(events) == 1
    assert events[0].source == "sec_press_releases"
    assert events[0].source_url == "https://www.sec.gov/newsroom/press-releases"
    store = LocalMetadataStore(tmp_path / "data" / "metadata")
    assert [event.source for event in store.list_source_events()] == ["sec_press_releases"]
    get_settings.cache_clear()
