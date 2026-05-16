# Runbooks

## Local Validation

```bash
python -m compileall packages apps services scripts
pytest
docker compose config
```

## Apply Local Postgres Migrations

```bash
docker compose up -d postgres
PYTHONPATH=packages python scripts/apply_postgres_migrations.py
```

## Apply Local ClickHouse Migrations

```bash
docker compose up -d clickhouse
PYTHONPATH=packages python scripts/apply_clickhouse_migrations.py
```

## Live Trading

No live trading runbook exists yet. Live execution is disabled by design.
