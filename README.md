# Hydra

[![CI](https://github.com/tantaouibahaa/hydra/actions/workflows/ci.yml/badge.svg)](https://github.com/tantaouibahaa/hydra/actions/workflows/ci.yml)

Hydra is a Polymarket market-intelligence and **paper-trading** research system. It records
the public CLOB order books in real time, links official-source announcements (SEC, Fed, FTC,
DOJ, CFTC, FDA, Federal Register, Congress, White House) to the markets they resolve, scans
multi-outcome (neg-risk) events for baskets that are mispriced *after fees and depth*, and
replays every paper decision against the book Hydra actually had at the time, including
what a slower reaction would have cost.

> **Paper trading only. Hydra has no live order execution.** There is no wallet, no API key,
> no order signing, and no code path that submits orders to Polymarket. Every "fill" is a
> simulation against recorded public order books. Nothing here is investment advice.

![Hydra report](docs/report.png)

## What it does

| Area | What Hydra does |
| --- | --- |
| **Real-time ingestion** | Subscribes to the public CLOB market WebSocket (`book`, `price_change`, `last_trade_price`, `tick_size_change`, `market_resolved`) with a 10 s `PING` heartbeat, stale-connection detection and exponential-backoff reconnects. Raw messages, full-depth snapshots, deltas, executable states and trades go to ClickHouse in batches. |
| **As-of replay** | `book_as_of` / an `ASOF JOIN` reconstruct the book Hydra had *received* at any instant (local receipt time, not venue time). |
| **Latency-aware attribution** | Each paper intent is re-filled at 0 s, 1 s, 5 s, 30 s and 5 min after the decision, walking depth up to its limit (partial and missed fills are first-class), then marked by exiting through the book at a horizon. PnL is decomposed into alpha, latency drift, half-spread, depth slippage, taker fees and exit cost; resolved markets also get settlement PnL. |
| **Neg-risk scanner** | Uses Gamma `/events` to check Σ YES asks < 1, Σ YES bids > 1 and the NO basket (< n − 1) at size-adjusted prices, sweeps basket size up to the thinnest leg's depth, subtracts the per-leg fee curve (`fee = C·rate·p·(1−p)`), and flags rule risk: augmented (open-ended) outcome sets, catch-all "Other" legs, closed legs, differing end dates, missing books, rules needing review. |
| **Source → market linking** | Feeds and index pages are split into one event per item, diffed by URL. Links require topical overlap with the market question; a link only becomes actionable when the market's rules name that source's domain as the resolution source. |
| **Contract intelligence** | Gamma metadata normalized into canonical markets (tokens, outcomes, neg-risk, tick size, fee schedule); a conservative rule parser extracts the primary source and flags ambiguity. |
| **Outputs** | `hydra report` writes a single static HTML file (Jinja + Plotly); a read-only FastAPI exposes `/markets`, `/discrepancies`, `/replay/{id}`, `/performance`. |

## Architecture

```mermaid
flowchart LR
  subgraph Public data
    G[Gamma API<br/>markets, events, tags]
    C[CLOB REST<br/>/book, /books]
    W[CLOB market WebSocket]
    S[Official feeds<br/>SEC, Fed, FTC, DOJ, ...]
  end

  subgraph Hydra
    D[Domain matcher<br/>+ pinned tags]
    R[Rule parser]
    ST[Stream processor<br/>local L2 books]
    SI[Per-item source<br/>extraction + diff]
    L[Linker]
    SC[Neg-risk scanner<br/>fees + depth + rule risk]
    P[Paper policies]
    X[Latency-aware simulator<br/>+ attribution]
  end

  subgraph Storage
    O[(Raw payloads<br/>object store)]
    PG[(Postgres or JSONL<br/>metadata)]
    CH[(ClickHouse<br/>snapshots, deltas, trades)]
  end

  G --> D --> R --> PG
  W --> ST --> CH
  C --> CH
  S --> SI --> L --> P
  D --> L
  ST --> SC --> P
  P --> X
  CH -- as-of books --> X --> PG
  G & C & S --> O
  PG & CH --> REP[hydra report / FastAPI]
```

The pipeline is one command, `hydra run --domain <id>`, which chains each cycle:
domain markets → rule parse → books for every candidate token (live stream cache, REST
fallback) → new source items → links → signals → paper intents → neg-risk scan →
simulation and attribution once the mark horizon has passed → replay windows that reference
ClickHouse snapshot ids.

Three paper policies ship, all deliberately simple and labelled as research probes rather
than claimed edges: `source_reaction` (buy YES at the ask when a fresh official item links
to a market whose rules name that source), `neg_risk_basket` (paper-execute every leg of a
basket that stays positive after fees with no blocking flag), and `large_print_follow`
(follow large taker buys seen on the stream, which makes the latency sweep easy to read).

## Quick start

Requires Python 3.12 ([uv](https://docs.astral.sh/uv/) recommended) and Docker.

```bash
uv venv -p 3.12 && uv pip install -e ".[dev]"
cp .env.example .env                      # set HYDRA_HTTP_USER_AGENT to your own contact
docker compose up -d                      # Postgres + ClickHouse (memory-capped)
.venv/bin/hydra migrate                   # tracked, apply-once migrations

# Offline: render the report from the committed sample dataset (no services needed)
.venv/bin/hydra report --source sample --out reports/sample.html

# Live: 30 minutes of the full pipeline with the WebSocket stream
.venv/bin/hydra run --domain policy_regulatory_business --duration 30m --metadata-backend postgres
HYDRA_METADATA_BACKEND=postgres .venv/bin/hydra report --out reports/live.html
.venv/bin/hydra stats
```

Other commands:

```bash
hydra discover-tags --domain policy_regulatory_business --write   # pin Gamma tag ids
hydra stream --duration 10m                                        # stream only
hydra export-sample                                                # refresh sample_data/
hydra api                                                          # FastAPI on :8000
```

The older single-purpose scripts under `scripts/` still work against fixtures and now
persist everything they produce (see `scripts/dev_bootstrap.sh`).

## Storage

* **Raw payloads**: content-addressed JSON under `.hydra-data/raw` (every Gamma, CLOB and
  source response that fed a decision).
* **Metadata**: one interface, two backends. JSONL (default, zero-dependency) or Postgres
  (`--metadata-backend postgres`). Every record type has a stable key; re-running a stage
  never duplicates rows (event records keep their first version, markets/rules/attributions
  upsert).
* **ClickHouse** (`migrations/clickhouse`): `book_snapshots` (full depth, arrays),
  `book_deltas`, `executable_market_states`, `last_trades`, `tick_size_changes`,
  `market_resolutions`, `raw_ws_messages` (ZSTD), `stream_events` (connects, reconnects,
  stale drops).

## Testing

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest -q            # unit tests + integration tests when Docker services are up
```

Integration tests create throwaway databases in the compose Postgres and ClickHouse and are
skipped when the services are not reachable. CI runs them against service containers and
fails instead of skipping.

## Known limitations

* Linking is lexical (topical overlap plus the resolution-source domain), not semantic; it
  is tuned for precision and will miss paraphrased announcements.
* The demo policies have no claimed edge. Results from a 30-minute window say more about
  execution costs than about alpha.
* Fills assume Hydra's paper size takes liquidity without moving other participants and
  without queue position. Maker orders are not modelled.
* The fee model is the published taker curve (`feeSchedule.rate`); rebates and fee tiers are
  ignored.
* Sources that block automated clients (or change their HTML) degrade gracefully to "no new
  items" and are logged.

See [`docs/`](docs) for the architecture notes, data contracts and runbooks, and
[`docs/research-thesis.md`](docs/research-thesis.md) for the original research thesis.
