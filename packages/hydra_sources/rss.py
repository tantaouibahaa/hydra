import xml.etree.ElementTree as ET

from hydra_sources.base import SourceDocument


def parse_rss_documents(xml_text: str, *, source: str) -> list[SourceDocument]:
    root = ET.fromstring(xml_text)
    documents: list[SourceDocument] = []
    for item in root.findall(".//item"):
        title = _text(item, "title")
        link = _text(item, "link") or ""
        description = _text(item, "description") or ""
        documents.append(
            SourceDocument(
                source=source,
                url=link,
                title=title,
                observed_at=None,
                body=description,
            )
        )
    return documents


def _text(element: ET.Element, child_name: str) -> str | None:
    child = element.find(child_name)
    if child is None or child.text is None:
        return None
    stripped = child.text.strip()
    return stripped or None
