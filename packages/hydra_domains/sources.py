import re

from hydra_schemas.domains import DomainConfig, WatchSource


def watch_source_id(source: WatchSource) -> str:
    if source.source_id:
        return source.source_id
    cleaned = re.sub(r"[^a-z0-9]+", "_", source.name.lower()).strip("_")
    return cleaned or "unknown_source"


def configured_source_ids(config: DomainConfig) -> set[str]:
    return {watch_source_id(source) for source in config.watch_sources}


def select_watch_sources(
    config: DomainConfig,
    *,
    source_id: str | None = None,
    limit: int | None = None,
) -> list[WatchSource]:
    sources = config.watch_sources
    if source_id:
        sources = [
            source
            for source in sources
            if watch_source_id(source) == source_id or source.name == source_id
        ]
        if not sources:
            raise ValueError(f"source {source_id} was not found in domain {config.domain_id}")
    if limit is not None:
        sources = sources[:limit]
    return sources
