from html.parser import HTMLParser
import re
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
