"""Tracked, apply-once migrations for Postgres and ClickHouse."""

from pathlib import Path

from hydra_storage.clickhouse import ClickHouseStore, split_statements
from hydra_storage.postgres import PostgresStore

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def apply_postgres_migrations(
    store: PostgresStore,
    directory: Path = MIGRATIONS_DIR / "postgres",
) -> list[str]:
    store.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
          filename TEXT PRIMARY KEY,
          applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    applied = {row["filename"] for row in store.execute("SELECT filename FROM schema_migrations")}
    newly_applied: list[str] = []
    for migration in sorted(directory.glob("*.sql")):
        if migration.name in applied:
            continue
        store.apply_sql_file(migration)
        store.execute(
            "INSERT INTO schema_migrations (filename) VALUES (%s)",
            (migration.name,),
        )
        newly_applied.append(migration.name)
    return newly_applied


def apply_clickhouse_migrations(
    store: ClickHouseStore,
    directory: Path = MIGRATIONS_DIR / "clickhouse",
) -> list[str]:
    store.execute(store.qualify("CREATE DATABASE IF NOT EXISTS hydra"))
    store.execute(
        store.qualify(
            """
        CREATE TABLE IF NOT EXISTS hydra.schema_migrations (
          filename String,
          applied_at DateTime64(3, 'UTC') DEFAULT now64(3)
        )
        ENGINE = MergeTree
        ORDER BY filename
        """
        )
    )
    applied = {
        row["filename"]
        for row in store.select_json_each_row("SELECT filename FROM hydra.schema_migrations")
    }
    newly_applied: list[str] = []
    for migration in sorted(directory.glob("*.sql")):
        if migration.name in applied:
            continue
        for statement in split_statements(store.qualify(migration.read_text())):
            store.execute(statement)
        store.execute_with_params(
            "INSERT INTO hydra.schema_migrations (filename) VALUES ({filename:String})",
            {"filename": migration.name},
        )
        newly_applied.append(migration.name)
    return newly_applied
