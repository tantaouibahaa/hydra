"""Per-item extraction from authoritative source index pages and feeds.

An index page or feed is fetched once, its raw body is stored, and every listed item
(press release, rule, filing) becomes its own ``SourceEvent``. Items are diffed by URL
(or title when there is no URL), so re-polling a source only yields genuinely new items.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from hydra_core.config import get_settings
from hydra_core.http import http_get
from hydra_domains.sources import watch_source_id
from hydra_schemas.domains import WatchSource
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.sources import SourceEvent
from hydra_sources.html import (
    HTMLDocumentParser,
    extract_index_items,
    extract_simple_entities,
    parse_html_source_event,
)
from hydra_sources.rss import parse_rss_documents
from hydra_storage.metadata import MetadataStore
from hydra_storage.object_store import LocalObjectStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceItem:
    url: str
    title: str
    observed_at: datetime | None = None
    body: str = ""


def source_item_event_id(source_id: str, url: str, title: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"source-item:{source_id}:{url or title}"))


def extract_items(source: WatchSource, body: str) -> list[SourceItem]:
    source_id = watch_source_id(source)
    if source.source_type == "rss":
        return [
            SourceItem(
                url=doc.url,
                title=doc.title or doc.url,
                observed_at=doc.observed_at,
                body=_strip_html(doc.body),
            )
            for doc in parse_rss_documents(body, source=source_id)
            if doc.title or doc.url
        ]
    if source.source_type == "html":
        return [
            SourceItem(url=url, title=title)
            for url, title in extract_index_items(
                body, base_url=source.url, item_url_pattern=source.item_url_pattern
            )
        ]
    raise ValueError(f"unsupported source_type for {source_id}: {source.source_type}")


def collect_watch_source(
    source: WatchSource,
    *,
    metadata_store: MetadataStore,
    raw_store: LocalObjectStore | None = None,
    fixture: Path | None = None,
    write_raw: bool = True,
    fetch_item_pages: int = 0,
    known_ids: set[str] | None = None,
) -> list[SourceEvent]:
    """Fetch one watched source and persist each *new* item as a SourceEvent."""
    settings = get_settings()
    source_id = watch_source_id(source)
    if fixture is not None:
        body = fixture.read_text()
    else:
        response = http_get(source.url)
        response.raise_for_status()
        body = response.text

    raw_event_id: str | None = None
    payload_hash: str | None = None
    if write_raw:
        raw_store = raw_store or LocalObjectStore(
            root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket
        )
        stored = raw_store.put_json(
            source=f"sources/{source_id}/{source.source_type}",
            payload={"url": source.url, "body": body},
        )
        payload_hash = stored.payload_hash
        envelope = RawEventEnvelope.from_stored_payload(
            source=source_id,
            source_type=f"{source.source_type}_index",
            source_url=source.url,
            stored_payload=stored,
            metadata={"collector": "source_items"},
        )
        raw_event_id = envelope.event_id
        metadata_store.save_raw_event(envelope)

    if known_ids is None:
        known_ids = {event.source_event_id for event in metadata_store.list_source_events()}

    items = extract_items(source, body)
    if not items and source.source_type == "html":
        # A single document rather than an index: keep the whole page as one event.
        event = parse_html_source_event(
            html=body,
            source=source_id,
            source_url=source.url,
            raw_event_id=raw_event_id,
            payload_hash=payload_hash,
        )
        event.source_tier = source.tier
        if event.source_event_id in known_ids:
            return []
        metadata_store.save_source_event(event)
        known_ids.add(event.source_event_id)
        return [event]

    new_events: list[SourceEvent] = []
    fetched = 0
    for item in items[: source.max_items]:
        event_id = source_item_event_id(source_id, item.url, item.title)
        if event_id in known_ids:
            continue
        text = item.body
        if not text and fetch_item_pages > fetched and item.url and fixture is None:
            text = _fetch_item_text(item.url)
            fetched += 1
        full_text = f"{item.title}\n{text}".strip()
        event = SourceEvent(
            source_event_id=event_id,
            raw_event_id=raw_event_id,
            source=source_id,
            source_type=f"{source.source_type}_item",
            source_url=item.url or source.url,
            title=item.title,
            observed_at=item.observed_at,
            text=full_text,
            payload_hash=payload_hash,
            source_tier=source.tier,
            extracted_entities=extract_simple_entities(full_text),
        )
        metadata_store.save_source_event(event)
        known_ids.add(event_id)
        new_events.append(event)
    return new_events


def _fetch_item_text(url: str, limit: int = 5000) -> str:
    try:
        response = http_get(url)
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - item pages are best-effort enrichment
        logger.warning("could not fetch source item %s: %s", url, exc)
        return ""
    return _strip_html(response.text)[:limit]


def _strip_html(text: str) -> str:
    if "<" not in text:
        return " ".join(text.split())
    parser = HTMLDocumentParser()
    parser.feed(text)
    return " ".join(" ".join(parser.text_parts).split())
