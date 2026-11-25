from pathlib import Path

from hydra_core.config import get_settings
from hydra_storage.clickhouse import ClickHouseConfig, ClickHouseStore
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.metadata import MetadataStore, NullMetadataStore
from hydra_storage.object_store import LocalObjectStore
from hydra_storage.postgres import PostgresConfig, PostgresStore

METADATA_BACKENDS = ("local", "postgres", "none")


def open_metadata_store(
    backend: str | None = None,
    *,
    metadata_dir: Path | None = None,
) -> MetadataStore:
    settings = get_settings()
    resolved = backend or settings.metadata_backend
    match resolved:
        case "local":
            return LocalMetadataStore(metadata_dir or settings.data_dir / "metadata")
        case "postgres":
            return PostgresStore(PostgresConfig(settings.postgres_dsn))
        case "none":
            return NullMetadataStore()
        case _:
            raise ValueError(f"metadata_backend must be one of: {', '.join(METADATA_BACKENDS)}")


def open_object_store() -> LocalObjectStore:
    settings = get_settings()
    return LocalObjectStore(root_dir=settings.raw_payload_dir, bucket=settings.object_store_bucket)


def open_clickhouse() -> ClickHouseStore:
    return ClickHouseStore(ClickHouseConfig(get_settings().clickhouse_url))
