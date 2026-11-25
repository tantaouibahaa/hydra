from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HYDRA_", env_file=".env", extra="ignore")

    env: str = "local"
    log_level: str = "INFO"
    data_dir: Path = Path(".hydra-data")
    raw_payload_dir: Path = Path(".hydra-data/raw")

    gamma_base_url: str = "https://gamma-api.polymarket.com"
    clob_base_url: str = "https://clob.polymarket.com"
    data_api_base_url: str = "https://data-api.polymarket.com"
    request_timeout_seconds: float = Field(default=15.0, gt=0)
    # Several official sources (notably sec.gov) reject requests without a descriptive
    # User-Agent that includes a contact address (sec.gov rejects noreply addresses).
    # Set HYDRA_HTTP_USER_AGENT to your own contact before polling sources regularly.
    http_user_agent: str = "hydra-research/0.1 research@example.com"

    postgres_dsn: str = "postgresql://hydra:hydra@localhost:5432/hydra"
    clickhouse_url: str = "http://hydra:hydra@localhost:8123"

    metadata_backend: str = "local"
    object_store_backend: str = "local"
    object_store_bucket: str = "hydra-raw"

    api_host: str = "127.0.0.1"
    api_port: int = 8000

    def ensure_local_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.raw_payload_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_local_dirs()
    return settings
