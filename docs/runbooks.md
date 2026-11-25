# Runbooks

## Local stack

```bash
docker compose up -d          # project "hydra": Postgres (512 MB cap) + ClickHouse (1.5 GB cap)
.venv/bin/hydra migrate       # tracked migrations; safe to re-run
docker compose down           # stop (volumes keep data)
```

If host port 5432 is taken, set `HYDRA_POSTGRES_PORT` and `HYDRA_POSTGRES_DSN` in `.env`.
ClickHouse server memory is capped by `docker/clickhouse/memory.xml`.

## Live paper run

```bash
.venv/bin/hydra run --domain policy_regulatory_business --duration 30m \
  --max-stream-tokens 200 --metadata-backend postgres
```

The run summary (per-cycle stats, stream stats, row counts) is written to
`.hydra-data/runs/<run_id>.json`. `hydra stats` prints current row counts.

## Report and sample data

```bash
HYDRA_METADATA_BACKEND=postgres .venv/bin/hydra report --out reports/live.html
HYDRA_METADATA_BACKEND=postgres .venv/bin/hydra export-sample   # refresh sample_data/
.venv/bin/hydra report --source sample --out reports/sample.html
```

## Refreshing pinned tags

```bash
.venv/bin/hydra discover-tags --domain policy_regulatory_business --write
```

## Live trading

There is no live trading runbook because there is no live execution path. Hydra only
simulates paper intents against recorded public order books.
