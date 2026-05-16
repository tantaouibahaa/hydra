# Hydra

Hydra is an engineering-first Polymarket intelligence project. The first goal is to collect trustworthy market and source data, normalize contract rules, and replay decisions before any live trading exists.

Read these first:

- `deep-research-report.md` for the research thesis.
- `agents.md` for repo-level agent guidance.
- `plan.md` for the build sequence.

## Local Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
docker compose up -d
```

## Validate

```bash
python -m compileall packages apps services scripts
pytest
docker compose config
```

## Run The API

```bash
PYTHONPATH=packages:apps/api uvicorn hydra_api.main:app --reload
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

## Collect A Small Market Sample

```bash
PYTHONPATH=packages:. python scripts/collect_once.py --limit 5
```

By default the collector writes raw Gamma market payloads to `.hydra-data/raw/hydra-raw/...` before printing normalized market records.

For offline development, use a fixture:

```bash
PYTHONPATH=packages:. python scripts/collect_once.py --fixture tests/fixtures/polymarket/sample_market.json
```

Executable book state can also be computed from a fixture:

```bash
PYTHONPATH=packages:. python scripts/collect_book.py --fixture tests/fixtures/polymarket/sample_book.json --requested-size 50
```

Authoritative source events can be parsed from HTML fixtures:

```bash
PYTHONPATH=packages:. python scripts/collect_source.py --source example-regulator --fixture tests/fixtures/sources/regulator_release.html
PYTHONPATH=packages:. python scripts/link_source_market.py --source-fixture tests/fixtures/sources/regulator_release.html --market-fixture tests/fixtures/polymarket/sample_market.json --source example-regulator
```

A paper-only decision artifact requires explicit side, price, and size:

```bash
PYTHONPATH=packages:. python scripts/paper_decision.py \
  --source-fixture tests/fixtures/sources/regulator_release.html \
  --market-fixture tests/fixtures/polymarket/sample_market.json \
  --book-fixture tests/fixtures/polymarket/sample_book.json \
  --source example-regulator \
  --side buy \
  --price 0.58 \
  --size 10
```

Data API trades and holders can be normalized from fixtures:

```bash
PYTHONPATH=packages:. python scripts/collect_trades.py --fixture tests/fixtures/polymarket/sample_trade.json
PYTHONPATH=packages:. python scripts/collect_holders.py --fixture tests/fixtures/polymarket/sample_holders.json
```

Hydra's first focused domain is policy/regulatory/business markets. The domain config stores the watchlist of official sources and the market-selection rules:

```bash
PYTHONPATH=packages:. python scripts/list_domain_sources.py --domain policy_regulatory_business
PYTHONPATH=packages:. python scripts/collect_domain_markets.py --domain policy_regulatory_business --limit 50
```

For offline development, the domain market collector can run against a mixed fixture and only emits matching candidates:

```bash
PYTHONPATH=packages:. python scripts/collect_domain_markets.py \
  --domain policy_regulatory_business \
  --fixture tests/fixtures/polymarket/domain_markets.json \
  --metadata-backend none
```

The same domain config can drive source collection. This fetches the configured official source URL unless a fixture is supplied:

```bash
PYTHONPATH=packages:. python scripts/collect_domain_sources.py \
  --domain policy_regulatory_business \
  --source sec_press_releases
```

To see what Hydra currently has for one domain market in local metadata:

```bash
PYTHONPATH=packages:. python scripts/link_domain_sources.py \
  --domain policy_regulatory_business \
  --market-id policy-market-1

PYTHONPATH=packages:. python scripts/domain_replay_summary.py \
  --domain policy_regulatory_business \
  --market-id policy-market-1
```

A deterministic replay window can be built from fixture artifacts:

```bash
PYTHONPATH=packages:. python scripts/replay_window.py \
  --source-fixture tests/fixtures/sources/regulator_release.html \
  --market-fixture tests/fixtures/polymarket/sample_market.json \
  --book-fixture tests/fixtures/polymarket/sample_book.json \
  --source example-regulator
```

Replay can also be loaded from persisted local metadata:

```bash
PYTHONPATH=packages:. python scripts/replay_from_metadata.py --market-id sample-market-1
```

The first structural scanner checks Yes/No complement pricing:

```bash
PYTHONPATH=packages:. python scripts/scan_discrepancy.py \
  --yes-book-fixture tests/fixtures/polymarket/sample_yes_book.json \
  --no-book-fixture tests/fixtures/polymarket/sample_no_book.json \
  --market-id sample-market-1 \
  --size 10
```

Paper intents can be converted into simulated fills and marked to a later book:

```bash
PYTHONPATH=packages:. python scripts/simulate_paper_fill.py \
  --entry-book-fixture tests/fixtures/polymarket/sample_book.json \
  --mark-book-fixture tests/fixtures/polymarket/sample_book.json \
  --market-id sample-market-1 \
  --token-id 123 \
  --side buy \
  --price 0.60 \
  --size 50
```

Strategy performance summaries can be produced from local metadata:

```bash
PYTHONPATH=packages:. python scripts/performance_report.py --market-id sample-market-1
```

The collector also writes local metadata JSONL by default:

```text
.hydra-data/metadata/raw_events.jsonl
.hydra-data/metadata/canonical_markets.jsonl
.hydra-data/metadata/book_snapshots.jsonl
.hydra-data/metadata/executable_market_states.jsonl
.hydra-data/metadata/source_events.jsonl
.hydra-data/metadata/market_source_links.jsonl
.hydra-data/metadata/signals.jsonl
.hydra-data/metadata/order_intents.jsonl
.hydra-data/metadata/simulated_fills.jsonl
.hydra-data/metadata/fill_attributions.jsonl
.hydra-data/metadata/trades.jsonl
.hydra-data/metadata/holders.jsonl
.hydra-data/metadata/domain_market_candidates.jsonl
```

To write metadata to Postgres instead, start the local stack, apply migrations, and pass `--metadata-backend postgres`:

```bash
docker compose up -d postgres
PYTHONPATH=packages python scripts/apply_postgres_migrations.py
PYTHONPATH=packages:. python scripts/collect_once.py --limit 5 --metadata-backend postgres
```

To verify ClickHouse migrations and fixture inserts locally:

```bash
docker compose up -d clickhouse
PYTHONPATH=packages python scripts/verify_clickhouse_roundtrip.py
```

## Current Scope

The scaffold includes:

- Local Docker services for Postgres, ClickHouse, Redis, and MinIO.
- Pydantic schemas for raw events, markets, rules, signals, and order intents.
- Local raw-payload persistence.
- A bounded Gamma market metadata collector.
- Local JSONL metadata persistence and a Postgres adapter path.
- A deterministic first-pass market normalizer.
- Executable CLOB book-state calculation.
- HTML source-event parsing and deterministic source-to-market linking.
- Review-only source-reaction signals and explicit paper order intents.
- Data API trade and holder normalizers.
- Policy/regulatory/business domain config, source watchlist, and market candidate filter.
- ClickHouse migration, insert, and fixture round-trip verification path.
- Deterministic replay windows from collected artifacts.
- Replay-window loading from local JSONL metadata.
- Paper-fill simulation and mark-to-market attribution.
- Strategy performance summaries from local metadata.
- Yes/No complement discrepancy scanner.
- A conservative rule parser that flags uncertainty.
- SQL migration starters.
- Unit tests for storage, market normalization, and rule parsing.

Live trading is intentionally not implemented.
