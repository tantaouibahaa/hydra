from datetime import UTC, datetime
from pathlib import Path

from hydra_schemas.domains import WatchSource
from hydra_sources.html import extract_index_items
from hydra_storage.local_metadata import LocalMetadataStore
from services.collectors.source_items import collect_watch_source

SEC = WatchSource(
    source_id="sec_press_releases",
    name="SEC Press Releases",
    url="https://www.sec.gov/newsroom/press-releases",
    source_type="html",
    item_url_pattern=r"/newsroom/press-releases/\d{4}-\d+",
)
FED = WatchSource(
    source_id="fed",
    name="Fed",
    url="https://www.federalreserve.gov/feeds/press_all.xml",
    source_type="rss",
)


def test_index_page_yields_one_event_per_item(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)

    events = collect_watch_source(
        SEC,
        metadata_store=store,
        fixture=Path("tests/fixtures/sources/sec_press_index.html"),
        write_raw=False,
    )

    assert [event.title for event in events] == [
        "SEC Investor Advisory Committee to Host Dec. 3 Virtual Meeting",
        "SEC Issues Proposal to Restructure the Consolidated Audit Trail",
        "SEC Approves Rule Change to List Spot Solana ETF",
    ]
    assert events[0].source_url.startswith("https://www.sec.gov/newsroom/press-releases/2026-118")
    assert len({event.source_event_id for event in events}) == 3


def test_repolling_only_returns_new_items(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    fixture = Path("tests/fixtures/sources/sec_press_index.html")
    collect_watch_source(SEC, metadata_store=store, fixture=fixture, write_raw=False)

    again = collect_watch_source(SEC, metadata_store=store, fixture=fixture, write_raw=False)

    assert again == []
    assert len(store.list_source_events()) == 3


def test_rss_items_carry_publication_time(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)

    events = collect_watch_source(
        FED,
        metadata_store=store,
        fixture=Path("tests/fixtures/sources/fed_press.xml"),
        write_raw=False,
    )

    assert len(events) == 2
    assert events[0].observed_at == datetime(2026, 12, 9, 19, 0, tzinfo=UTC)
    assert "25 basis points" in events[0].text
    assert events[0].source_type == "rss_item"


def test_index_heuristic_without_pattern_skips_navigation() -> None:
    html = Path("tests/fixtures/sources/sec_press_index.html").read_text()

    items = extract_index_items(html, base_url="https://www.sec.gov/newsroom/press-releases")

    urls = [url for url, _ in items]
    assert "https://www.sec.gov/about" not in urls
    assert len(urls) >= 3
