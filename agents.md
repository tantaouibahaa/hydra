# Hydra Agent Guide

## Project

Hydra is an engineering-first Polymarket intelligence and execution project. The current source of truth is `deep-research-report.md`; read it before making product, architecture, or strategy decisions.

The intended direction is not a generic LLM forecasting bot. Hydra should compound backend, data, automation, and AI-system work into a narrow edge: authoritative-source reaction, rules-aware market mapping, replayable evidence, and only later selective execution.

## Strategic Defaults

- Start narrow. Prefer one well-understood market domain over broad coverage.
- Treat official resolution sources as first-class inputs. News and social feeds are secondary until corroborated.
- Build immutable data capture before dashboards, predictors, or trading interfaces.
- Preserve raw payloads before normalization so every decision can be replayed.
- Every signal should carry evidence, timestamps, source confidence, linked markets, and explicit uncertainty.
- Execution quality matters. Model spread, fees, depth, order delays, tick changes, venue restarts, and cancellation behavior before assuming edge.
- Paper trade first. Do not add live order placement as a default behavior.

## Non-Goals

- Do not build a standalone LLM probability bot as the core strategy.
- Do not start with raw latency competition in fast crypto or top sports markets.
- Do not treat cross-platform arbitrage as an MVP before rule normalization is solved.
- Do not rely on displayed Polymarket odds when executable bid, ask, depth, and size-adjusted fill price are available.
- Do not scale capital or automation before replay, risk controls, and post-fee attribution exist.

## Architecture Principles

When adding code, keep the main services conceptually separated:

- Collectors ingest raw Polymarket data, external source data, comments, trades, books, and market metadata.
- Storage keeps immutable raw events separately from normalized analytical and operational state.
- Contract intelligence owns canonical market records, token IDs, condition IDs, grouped relationships, negative-risk flags, fee metadata, tick sizes, source rules, and edge cases.
- Signal services link source events to markets and produce evidence-backed state objects.
- Replay services reconstruct what Hydra knew at a given local receipt time.
- Execution services, if introduced, consume explicit order intents and enforce risk controls rather than embedding strategy logic directly.

Prefer schemas and typed boundaries over ad hoc string matching. Any parser that reads market rules, source text, or contract relationships should expose confidence and a path for manual review when uncertain.

## AI Usage

Use AI as a research and structuring layer, not as an autonomous trading authority.

Good AI jobs:

- Extract entities from market rules and source documents.
- Link source events to candidate markets.
- Summarize evidence bundles.
- Detect contradictions between sources.
- Explain uncertainty and missing evidence.

Bad AI jobs:

- Directly placing orders from model output.
- Producing uncited probabilities as the primary signal.
- Overriding hard execution, risk, or rule checks.

## Trading And Risk Guardrails

- Live trading must require an explicit user request and a clearly configured live environment.
- Default implementations should be read-only, simulation-only, or paper-trading-only.
- Any live execution path must include idempotent order intents, worst-price limits, inventory limits, cancel-all controls, heartbeat or liveness checks, and auditable logs.
- Compute expected value after spread, fees, slippage, delay, and fill probability.
- Mark markets higher risk when resolution depends on fragile external measurements, narrow time windows, ambiguous wording, or manipulable references.
- Keep strategy metrics separate from system metrics. Track both alpha quality and operational quality.

## Repo Hygiene

- The application lives in `packages/hydra_*`, `services/` (collectors, jobs, the `hydra` CLI and pipeline) and `apps/api`.
- Before adding dependencies, document the commands they need here and in the README.
- Keep changes small and aligned with the current project stage.
- Avoid broad refactors or speculative framework setup unless the user asks for implementation scaffolding.
- Prefer durable notes, schemas, scripts, and replayable artifacts over one-off analysis.

## Validation

Use these baseline commands after code changes:

- `.venv/bin/ruff check . && .venv/bin/ruff format --check .`
- `.venv/bin/pytest -q` (integration tests run when `docker compose up -d` is up)
- `docker compose config`

For early research or data-work changes, validation should usually include:

- A small fixture or captured sample.
- A deterministic parser or normalization check.
- A replay or dry-run path.
- A clear statement of what was not verified.

## Working Rule

If a decision conflicts with `deep-research-report.md`, call out the conflict explicitly and explain why the newer decision is justified. Hydra's default bias is disciplined infrastructure first, then signals, then paper trading, then constrained execution.
