import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from hydra_sources.base import SourceDocument

ATOM = "{http://www.w3.org/2005/Atom}"
DC = "{http://purl.org/dc/elements/1.1/}"


def parse_rss_documents(xml_text: str, *, source: str) -> list[SourceDocument]:
    """Parse RSS 2.0 items or Atom entries into per-item documents."""
    root = ET.fromstring(xml_text)
    documents: list[SourceDocument] = []
    for item in root.findall(".//item"):
        documents.append(
            SourceDocument(
                source=source,
                url=_text(item, "link") or _text(item, "guid") or "",
                title=_text(item, "title"),
                observed_at=parse_feed_datetime(_text(item, "pubDate") or _text(item, f"{DC}date")),
                body=_text(item, "description") or "",
            )
        )
    for entry in root.findall(f".//{ATOM}entry"):
        link = entry.find(f"{ATOM}link")
        documents.append(
            SourceDocument(
                source=source,
                url=(link.get("href") if link is not None else None)
                or _text(entry, f"{ATOM}id")
                or "",
                title=_text(entry, f"{ATOM}title"),
                observed_at=parse_feed_datetime(
                    _text(entry, f"{ATOM}updated") or _text(entry, f"{ATOM}published")
                ),
                body=_text(entry, f"{ATOM}summary") or _text(entry, f"{ATOM}content") or "",
            )
        )
    return documents


def parse_feed_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _text(element: ET.Element, child_name: str) -> str | None:
    child = element.find(child_name)
    if child is None or child.text is None:
        return None
    stripped = " ".join(child.text.split())
    return stripped or None
