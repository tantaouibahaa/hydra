from pathlib import Path

from hydra_sources.html import parse_html_source_event


def test_parse_html_source_event_extracts_title_text_and_entities() -> None:
    html = Path("tests/fixtures/sources/regulator_release.html").read_text()

    event = parse_html_source_event(
        html=html,
        source="example-regulator",
        source_url="https://example.gov/approvals",
    )

    assert event.title == "Example Regulator Approval Notice"
    assert "approved the product" in event.text
    assert "Example Regulator Approval Notice" in event.extracted_entities
    assert event.source_tier == "authoritative"
