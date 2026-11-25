from hydra_report.data import ReportDataset, load_live_dataset
from hydra_report.render import render_report
from hydra_storage.local_metadata import LocalMetadataStore
from tests.unit.test_pipeline import test_single_cycle_runs_every_stage as run_pipeline_cycle


def test_report_renders_every_section_from_a_pipeline_run(tmp_path, monkeypatch) -> None:
    run_pipeline_cycle(tmp_path, monkeypatch)
    dataset = load_live_dataset(store=LocalMetadataStore(tmp_path / "meta"), use_clickhouse=False)

    assert dataset.discrepancies
    assert dataset.replays and dataset.replays[0].series
    assert {row.latency_bucket for row in dataset.latency} >= {"0s", "1s", "5m"}
    assert dataset.performance

    out = render_report(dataset, tmp_path / "report.html", plotlyjs="cdn")
    html = out.read_text()

    assert "Paper trading only" in html
    for heading in (
        "basket discrepancies",
        "Replay timelines",
        "Latency sensitivity",
        "PnL attribution",
    ):
        assert heading in html
    assert html.count("plotly-graph-div") >= 4

    # The dataset round-trips through JSON, which is how the committed sample is stored.
    assert ReportDataset.model_validate_json(dataset.model_dump_json()) == dataset


def test_committed_sample_renders_offline(tmp_path) -> None:
    from pathlib import Path

    from hydra_report.data import DEFAULT_SAMPLE_DIR, SAMPLE_FILE, load_sample_dataset

    if not (Path(DEFAULT_SAMPLE_DIR) / SAMPLE_FILE).exists():
        import pytest

        pytest.skip("sample dataset not exported yet")
    out = render_report(load_sample_dataset(), tmp_path / "sample.html", plotlyjs="inline")

    assert out.stat().st_size > 1_000_000  # plotly.js is inlined for offline viewing
