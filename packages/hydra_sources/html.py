import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from uuid import NAMESPACE_URL, uuid5

from hydra_schemas.sources import SourceEvent


class HTMLDocumentParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self.title_parts.append(text)
        self.text_parts.append(text)


def parse_html_source_event(
    *,
    html: str,
    source: str,
    source_url: str | None = None,
    raw_event_id: str | None = None,
    payload_hash: str | None = None,
) -> SourceEvent:
    parser = HTMLDocumentParser()
    parser.feed(html)
    title = " ".join(parser.title_parts) or None
    text = "\n".join(parser.text_parts)
    source_event_key = f"{source}:{source_url or ''}:{payload_hash or text[:200]}"
    return SourceEvent(
        source_event_id=str(uuid5(NAMESPACE_URL, source_event_key)),
        raw_event_id=raw_event_id,
        source=source,
        source_type="html",
        source_url=source_url,
        title=title,
        text=text,
        payload_hash=payload_hash,
        extracted_entities=extract_simple_entities(f"{title or ''}\n{text}"),
    )


def extract_simple_entities(text: str) -> list[str]:
    entities: list[str] = []
    for segment in re.split(r"[\n.!?]+", text):
        current: list[str] = []
        for token in segment.split():
            cleaned = token.strip(".,:;!?()[]{}")
            if cleaned[:1].isupper() and len(cleaned) > 2:
                current.append(cleaned)
                continue
            if len(current) >= 2:
                entities.append(" ".join(current))
            current = []
        if len(current) >= 2:
            entities.append(" ".join(current))
    return list(dict.fromkeys(entities))


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, " ".join(" ".join(self._text).split())))
            self._href = None


def extract_index_items(
    html: str,
    *,
    base_url: str,
    item_url_pattern: str | None = None,
    min_title_length: int = 20,
) -> list[tuple[str, str]]:
    """Return (absolute_url, title) for item links on an index/listing page.

    With ``item_url_pattern`` only matching URLs count; otherwise a heuristic keeps same-host
    links with descriptive anchor text and at least two path segments (skipping navigation).
    """
    collector = _LinkCollector()
    collector.feed(html)
    base = urlparse(base_url)
    pattern = re.compile(item_url_pattern) if item_url_pattern else None
    items: dict[str, str] = {}
    for href, title in collector.links:
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        url = urljoin(base_url, href).split("#", 1)[0]
        parsed = urlparse(url)
        if pattern is not None:
            if not pattern.search(url):
                continue
        else:
            segments = [segment for segment in parsed.path.split("/") if segment]
            if parsed.netloc != base.netloc or len(segments) < 2:
                continue
            if len(title) < min_title_length or url.rstrip("/") == base_url.rstrip("/"):
                continue
        if title and url not in items:
            items[url] = title
    return list(items.items())
