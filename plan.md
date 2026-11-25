# Hydra Scaffolding Plan

## Objective

Hydra should become a narrow, replayable Polymarket intelligence system before it becomes a trading system. The first architecture should prove that Hydra can:

- Collect trustworthy market and source data.
- Normalize contracts, rules, books, trades, and source events.
- Link authoritative external events to relevant markets.
- Replay what the system knew at a specific time.
- Simulate decisions with post-fee, post-spread execution assumptions.
- Keep live trading disabled until explicitly introduced with guardrails.

This plan intentionally starts with infrastructure and paper decisions. Live execution is a later phase.

## Current Implementation Status

Implemented:

- Python project scaffold, local config, structured logging, and API health endpoint.
- Docker Compose config for Postgres and ClickHouse (memory-capped).
- Local raw payload persistence under `.hydra-data/raw`.
- Local JSONL metadata persistence under `.hydra-data/metadata`.
- Postgres migration starter and adapter path for raw events and canonical markets.
- Gamma market metadata collector and normalizer.
- CLOB book fixture/live collector path and executable market-state calculator.
- Data API trade and holder fixture/live collector paths.
- Policy/regulatory/business domain config, official-source watchlist, and market candidate filter.
- Domain source collection through the configured watchlist.
- Domain source-to-candidate linking from local metadata.
- Domain replay artifact summary from local metadata.
- Conservative rule parser with manual-review flags.
- HTML authoritative-source parser.
- Deterministic source-to-market linker.
- Review-only source-reaction signal builder.
- Explicit paper order intent helper and paper adapter.
- Deterministic replay-window builder from source, market-state, signal, and paper-intent artifacts.
- Replay-window loading from local JSONL metadata by market id.
- Paper-fill simulation and mark-to-market attribution.
- ClickHouse migration, insert, and fixture round-trip verification script.
- ClickHouse writes verified against a running local ClickHouse container.
- Strategy performance summaries from local metadata.
- Yes/No complement discrepancy scanner.
- Fixture-backed tests and `scripts/dev_bootstrap.sh` validation.

Implemented in v1:

- CLOB WebSocket ingestion (book, price_change, last_trade_price, tick_size_change) with heartbeat and reconnect into ClickHouse.
- ClickHouse as-of replay (`book_as_of`, ASOF JOIN) and a 0/1/5/30/300 s latency sweep.
- Attribution into alpha, latency, spread, depth, fees, exit, partial/missed fills and settlement PnL.
- Fee-aware, depth-capped neg-risk basket scanner over Gamma events with rule-risk flags.
- Data-driven Gamma tag discovery with pinned `gamma_tag_ids`.
- `hydra run` orchestrator, `hydra report` static HTML report, read-only FastAPI endpoints.

Still not implemented (by design or deferred):

- Any live execution adapter (paper only).
- Semantic (embedding/LLM) source linking; linking is lexical plus resolution-source domain.
- Maker-order and queue-position simulation.

## Recommended Stack

Use a boring backend-heavy stack:

- Python for collectors, parsers, signal jobs, replay, and analysis.
- FastAPI for a small internal API once there is state worth exposing.
- Pydantic for typed event envelopes and parser outputs.
- Postgres for canonical metadata, contracts, signals, and execution state.
- ClickHouse for high-volume ticks, books, trades, source events, and replay queries.
- Redis for hot state such as current books, dedupe keys, and job coordination.
- S3-compatible object storage for immutable raw payloads.
- Docker Compose for the local dev stack.
- Alembic for Postgres migrations.
- Plain SQL migrations for ClickHouse.

Avoid a frontend until the data plane and replay path are useful. Early visibility should come from CLI commands, notebooks, and small API endpoints.

## Initial Repo Layout

Create the scaffold in one pass, but keep most modules empty until each phase needs them.

```text
hydra/
  agents.md
  deep-research-report.md
  plan.md
  README.md
  pyproject.toml
  .env.example
  docker-compose.yml
  apps/
    api/
      hydra_api/
        __init__.py
        main.py
        routes/
  packages/
    hydra_core/
      __init__.py
      config.py
      logging.py
      time.py
    hydra_schemas/
      __init__.py
      events.py
      markets.py
      rules.py
      signals.py
      execution.py
    hydra_storage/
      __init__.py
      object_store.py
      postgres.py
      clickhouse.py
      redis.py
    hydra_polymarket/
      __init__.py
      gamma.py
      clob.py
      data_api.py
      websocket.py
    hydra_sources/
      __init__.py
      base.py
      rss.py
      html.py
      filings.py
    hydra_contracts/
      __init__.py
      parser.py
      linker.py
      constraints.py
    hydra_signals/
      __init__.py
      source_reaction.py
      discrepancy.py
      scoring.py
    hydra_replay/
      __init__.py
      timeline.py
      simulator.py
      attribution.py
    hydra_risk/
      __init__.py
      fees.py
      liquidity.py
      limits.py
    hydra_execution/
      __init__.py
      paper.py
      intents.py
      live_disabled.py
  services/
    collectors/
      market_metadata.py
      clob_books.py
      trades.py
      holders.py
      source_events.py
    jobs/
      normalize_markets.py
      parse_rules.py
      link_sources.py
      build_replay_windows.py
  migrations/
    postgres/
    clickhouse/
  scripts/
    dev_bootstrap.sh
    collect_once.py
    replay_window.py
    paper_decision.py
  tests/
    fixtures/
      polymarket/
      sources/
    unit/
    integration/
  docs/
    architecture.md
    data-contracts.md
    runbooks.md
```

## Core Data Model

Everything should pass through a common event envelope before normalization.

Minimum raw event envelope:

```text
event_id
source
source_type
source_url
received_at
observed_at
payload_hash
raw_object_path
parser_version
ingest_version
```

Canonical market records should include:

```text
market_id
event_id
condition_id
token_ids
slug
question
description
rules_text
resolution_source
end_time
category
active
closed
negative_risk
tick_size
fee_config
taker_order_delay
group_key
created_at
updated_at
```

Parsed rule records should include:

```text
market_id
parser_version
primary_source
resolution_deadline
allowed_edge_cases
excluded_edge_cases
regulation_time_only
measurement_window
source_confidence
ambiguity_flags
requires_manual_review
evidence
```

Signal records should include:

```text
signal_id
strategy
market_id
source_event_ids
generated_at
decision_time
direction
confidence
uncertainty_reason
fair_value_estimate
best_bid
best_ask
size_adjusted_fill_price
spread
fees_estimate
expected_value_after_costs
recommended_action
paper_order_intent_id
```

## Phase 0: Project Bootstrap

Goal: make the repo runnable without pretending the system exists yet.

Tasks:

- Add `README.md` with the Hydra purpose and local setup.
- Add `pyproject.toml` with Python package configuration.
- Add `.env.example` with local database, Redis, object storage, and API config.
- Add `docker-compose.yml` for Postgres, ClickHouse, Redis, and MinIO.
- Add typed config loading.
- Add structured logging with local JSON logs.
- Add empty package boundaries and imports.
- Add a basic health endpoint in `apps/api`.

Validation:

- `python -m compileall packages apps services scripts`
- `pytest`
- `docker compose config`
- API health endpoint returns local status once services are running.

Definition of done:

- A new developer can clone the repo, copy `.env.example`, run the local stack, and execute a no-op health check.

## Phase 1: Raw Data Plane

Goal: collect raw Polymarket and source payloads without lossy transformations.

Build collectors for:

- Gamma market metadata.
- CLOB books and spreads.
- CLOB WebSocket book updates.
- Data API trades.
- Data API holders.
- Selected authoritative source feeds for one initial domain.

Initial domain:

- Start with policy/regulatory/business markets because they are slower, source-driven, and usually resolve from official documents.
- Do not start with five-minute crypto or broad sports.

Storage behavior:

- Write every raw payload to object storage first.
- Store the event envelope and object path in Postgres.
- Store high-volume normalized book/trade rows in ClickHouse only after raw persistence succeeds.
- Use payload hashes for dedupe.

Validation:

- Collector dry-run mode writes fixture files only.
- Collector live mode can ingest a small bounded sample.
- Re-running a collector does not duplicate already-seen payloads.
- Raw object paths are resolvable from database records.

Definition of done:

- Hydra can collect a bounded set of markets and market data, preserve raw payloads, and prove where each normalized row came from.

## Phase 2: Contract Intelligence

Goal: make market rules machine-readable enough to support linking, filtering, and risk checks.

Build:

- Canonical market normalizer.
- Rule parser for market descriptions and resolution text.
- Source extractor for primary resolution sources.
- Grouping and relationship linker.
- Negative-risk and complement-set detector.
- Manual-review queue for ambiguous parsing.

Parser output should never silently invent certainty. If a field is guessed, attach confidence and evidence.

Validation:

- Unit fixtures for representative market descriptions.
- Snapshot tests for parsed rule records.
- Manual-review flag appears on ambiguous or missing source rules.
- Parsed records retain pointers back to raw market payloads.

Definition of done:

- Hydra can answer: what source resolves this market, what tokens represent it, what edge cases matter, and whether it belongs to a related market group.

## Phase 3: Executable Market State

Goal: compute the real executable state instead of relying on displayed odds.

Build:

- Live book snapshot model.
- Best bid and best ask calculator.
- Synthetic midpoint calculator.
- Size-adjusted fill price calculator.
- Spread and depth metrics.
- Fee estimator.
- Tick-size change handling.
- Market delay and status flags.

Do not place orders in this phase.

Validation:

- Book fixtures produce deterministic best bid, best ask, midpoint, and fill prices.
- Wide-spread markets are explicitly marked as display-price-risky.
- Fee estimates are visible in every simulated expected-value calculation.

Definition of done:

- Hydra can compute a truthful executable view for a market and explain why screen odds may be misleading.

## Phase 4: Authoritative-Source Reaction

Goal: create evidence-backed source events and link them to markets.

Build source connectors in priority order:

- Official webpages and RSS feeds.
- Government or regulator pages.
- Court or filing sources.
- Company investor-relations and press-release pages.
- Weather or statistical agencies if the first domain needs them.

Build signal flow:

- Source event ingestion.
- Entity extraction.
- Market candidate search.
- Rule-aware market linking.
- Evidence bundle generation.
- Confidence and uncertainty scoring.
- Human-review output for uncertain links.

AI can help extract entities and summarize evidence, but it should not make the final trading decision.

Validation:

- Fixtures for source pages or feed items.
- Linker precision checks on known source-to-market examples.
- Every signal includes source evidence and parser version.
- False positives are logged and reviewable.

Definition of done:

- Hydra can identify that an official source event may affect specific markets and produce a reviewable, timestamped signal object.

## Phase 5: Replay And Simulation

Goal: make every signal and hypothetical decision replayable.

Build:

- Timeline query that joins source events, market metadata, books, trades, and generated signals.
- Replay windows around selected events.
- Paper decision simulator.
- Latency sensitivity simulation.
- Fee and spread attribution.
- Missed-fill and partial-fill modeling.

Questions the replay system must answer:

- What did Hydra know at decision time?
- What did the book look like before and after the signal?
- Would the signal survive a slower reaction?
- Did the edge remain after spread, fees, and execution assumptions?
- Was the parser or source linker wrong?

Validation:

- Replay from fixtures is deterministic.
- Simulated order intents reference exact book snapshots.
- Attribution separates signal quality from execution quality.

Definition of done:

- Hydra can evaluate a signal without using future data or contaminated labels.

## Phase 6: Paper Trading

Goal: create paper order intents and performance tracking without live trading.

Build:

- Paper OMS.
- Order intent schema.
- Strategy config.
- Risk config.
- Simulated fills from book snapshots.
- PnL by strategy, market, source type, and latency bucket.
- Review dashboard or CLI report.

Rules:

- Paper trading is the default.
- Strategies should produce order intents, not direct venue calls.
- Every paper order must include the evidence bundle and market-state snapshot used to justify it.

Validation:

- Paper orders can be replayed from stored events.
- PnL report includes spread, fees, slippage, and missed-fill assumptions.
- Strategy changes are versioned.

Definition of done:

- Hydra can run a strategy in paper mode for a selected domain and produce useful post-trade analysis.

## Phase 7: Discrepancy Scanner

Goal: find structural pricing inconsistencies without relying on broad forecasting.

Build scanners for:

- Yes/No complement mismatches.
- Grouped multi-outcome parity breaks.
- Negative-risk conversion opportunities.
- Related-market stale links.
- Fee-adjusted basket mispricing.

This should stay non-trading until the parser, grouping logic, and replay engine prove reliable.

Validation:

- Scanner explains each constraint used.
- Scanner rejects opportunities where fees, spread, or low depth erase the edge.
- Every alert links back to market rules and book state.

Definition of done:

- Hydra can produce a ranked list of structural discrepancies with executable-cost estimates and rule-risk flags.

## Phase 8: Constrained Execution

Goal: only after paper trading shows durable edge, add a narrow live execution path.

Preconditions:

- Explicit user approval.
- Separate live environment.
- Dedicated wallet and limited capital.
- Kill switch.
- Cancel-all operation.
- Worst-price limits.
- Inventory limits by market and market group.
- Per-strategy budget limits.
- Full audit logging.
- Dry-run parity with paper OMS.

Build:

- Live order adapter behind an interface.
- Live-disabled default adapter.
- Idempotent order intents.
- Protected API-key and signing configuration.
- Venue liveness checks.
- Heartbeat and cancel watchdog.
- Manual approval mode before full automation.

Validation:

- Unit tests prove live adapter cannot run without explicit live config.
- Dry-run and paper mode remain default.
- Manual approval mode records approvals and rejects stale intents.
- Cancel-all is tested in a safe environment before any live deployment.

Definition of done:

- Hydra can place tightly bounded live orders only when explicitly configured, and every order is auditable from source event to final venue response.

## Milestone Order

Build in this order:

1. Repo bootstrap.
2. Local infra.
3. Raw market metadata collector.
4. Raw object storage and event envelopes.
5. Canonical market normalizer.
6. Rule parser.
7. Book/trade collectors.
8. Executable market-state calculator.
9. One authoritative-source connector.
10. Market linker.
11. Replay windows.
12. Paper OMS.
13. Strategy reports.
14. Discrepancy scanner.
15. Constrained live execution.

Do not skip from step 8 to live execution. The replay and paper layers are the safety rails.

## First Useful Slice

The first implementation slice should be:

- `docker-compose.yml` with Postgres, ClickHouse, Redis, and MinIO.
- Python package scaffold.
- Config and logging.
- Gamma market metadata collector with bounded `--limit`.
- Raw payload persistence to local object storage.
- Postgres event envelope table.
- Canonical market table.
- A CLI command that collects markets and prints normalized records.
- Fixture-backed parser tests for one or two market examples.

This slice gives Hydra a spine without committing to a strategy too early.

## Operating Metrics

Track these from the beginning:

- Collector uptime.
- Ingest latency by source.
- Raw payload write success rate.
- Normalization failure rate.
- Parser confidence distribution.
- Manual-review queue size.
- Market coverage for the chosen domain.
- Replay completeness.
- Source-to-market link precision.
- Signal false-positive rate.
- Paper PnL after spread and fees.
- Paper PnL by latency bucket.

## Security And Safety

- Keep secrets out of the repo.
- Separate read-only API config from trading config.
- Default all execution adapters to disabled.
- Never store private keys in plain text.
- Use a dedicated low-capital wallet for any future live tests.
- Log order intent IDs, not sensitive signing material.
- Treat regulatory and platform access constraints as runtime checks, not assumptions.

## Decision Rules

- If data quality is weak, fix ingestion before strategy.
- If parser confidence is weak, route to manual review before signal generation.
- If executable spread erases expected value, do not trade.
- If a market has ambiguous rules or fragile external measurement, mark it high risk.
- If replay cannot reconstruct a decision, the decision should not count in performance.
- If paper edge disappears after latency, fees, or slippage, do not add live execution.

## Near-Term Open Questions

- Which first domain should Hydra target?
- Should the first deployment be local-only, a single VPS, or cloud services?
- How much historical data should be backfilled before paper trading?
- Which source types are worth building first for the selected domain?
- What capital and risk limits would apply if live execution is ever enabled?
- Should Hydra optimize for private trading, an alert terminal, routed flow, or all three over time?
