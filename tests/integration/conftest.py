"""Integration fixtures against the dockerized Postgres and ClickHouse.

Tests are skipped when a service is unreachable, so `pytest` stays green on a laptop
without Docker; CI runs them against service containers. Each session uses a dedicated
`hydra_test` database so local development data is never touched.
"""

import os
import uuid
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg2
import pytest

from hydra_core.config import get_settings
from hydra_storage.clickhouse import ClickHouseConfig, ClickHouseStore
from hydra_storage.migrations import apply_clickhouse_migrations, apply_postgres_migrations
from hydra_storage.postgres import PostgresConfig, PostgresStore


def _unavailable(reason: str) -> None:
    # CI sets HYDRA_REQUIRE_INTEGRATION so a missing service fails instead of skipping.
    if os.environ.get("HYDRA_REQUIRE_INTEGRATION"):
        pytest.fail(reason)
    pytest.skip(reason)


def _with_database(dsn: str, database: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{database}"))


@pytest.fixture(scope="session")
def postgres_dsn() -> str:
    base_dsn = get_settings().postgres_dsn
    try:
        admin = psycopg2.connect(base_dsn, connect_timeout=3)
    except psycopg2.OperationalError as exc:
        _unavailable(f"postgres unavailable: {exc}")
    admin.autocommit = True
    database = f"hydra_test_{uuid.uuid4().hex[:8]}"
    with admin.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE {database}")
    yield _with_database(base_dsn, database)
    with admin.cursor() as cursor:
        cursor.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
            (database,),
        )
        cursor.execute(f"DROP DATABASE IF EXISTS {database}")
    admin.close()


@pytest.fixture()
def pg_store(postgres_dsn: str):
    store = PostgresStore(PostgresConfig(postgres_dsn))
    apply_postgres_migrations(store)
    yield store
    store.close()


@pytest.fixture(scope="session")
def clickhouse_store():
    url = get_settings().clickhouse_url
    try:
        httpx.get(url.rstrip("/") + "/ping", timeout=3).raise_for_status()
    except httpx.HTTPError as exc:
        _unavailable(f"clickhouse unavailable: {exc}")
    database = f"hydra_test_{uuid.uuid4().hex[:8]}"
    store = ClickHouseStore(ClickHouseConfig(url, database=database))
    apply_clickhouse_migrations(store)
    yield store
    store.execute(f"DROP DATABASE IF EXISTS {database}")
