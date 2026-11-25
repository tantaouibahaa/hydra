-- Market-stream tables fed by the CLOB WebSocket (hydra stream / hydra run).
-- received_at is local receipt time (what Hydra knew, when); exchange_ts is the venue time.

-- The 001 book_snapshots table was never written; replace it with full-depth snapshots.
DROP TABLE IF EXISTS hydra.book_snapshots;

CREATE TABLE hydra.book_snapshots (
  snapshot_id String,
  market_id String,
  token_id String,
  exchange_ts DateTime64(3, 'UTC'),
  received_at DateTime64(3, 'UTC'),
  source LowCardinality(String),
  bid_prices Array(Float64),
  bid_sizes Array(Float64),
  ask_prices Array(Float64),
  ask_sizes Array(Float64),
  best_bid Nullable(Float64),
  best_ask Nullable(Float64),
  mid Nullable(Float64),
  spread Nullable(Float64),
  tick_size Nullable(Float64),
  book_hash String
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(received_at)
ORDER BY (token_id, received_at);

CREATE TABLE IF NOT EXISTS hydra.book_deltas (
  received_at DateTime64(3, 'UTC'),
  exchange_ts DateTime64(3, 'UTC'),
  market_id String,
  token_id String,
  side LowCardinality(String),
  price Float64,
  size Float64,
  best_bid Nullable(Float64),
  best_ask Nullable(Float64),
  delta_hash String
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(received_at)
ORDER BY (token_id, received_at);

CREATE TABLE IF NOT EXISTS hydra.last_trades (
  received_at DateTime64(3, 'UTC'),
  exchange_ts DateTime64(3, 'UTC'),
  market_id String,
  token_id String,
  price Float64,
  size Float64,
  side LowCardinality(String),
  fee_rate_bps Nullable(Float64),
  transaction_hash String
)
ENGINE = MergeTree
ORDER BY (token_id, received_at);

CREATE TABLE IF NOT EXISTS hydra.tick_size_changes (
  received_at DateTime64(3, 'UTC'),
  exchange_ts DateTime64(3, 'UTC'),
  market_id String,
  token_id String,
  old_tick_size Nullable(Float64),
  new_tick_size Nullable(Float64)
)
ENGINE = MergeTree
ORDER BY (token_id, received_at);

CREATE TABLE IF NOT EXISTS hydra.market_resolutions (
  received_at DateTime64(3, 'UTC'),
  market_id String,
  winning_asset_id String,
  winning_outcome String
)
ENGINE = MergeTree
ORDER BY (market_id, received_at);

CREATE TABLE IF NOT EXISTS hydra.raw_ws_messages (
  received_at DateTime64(3, 'UTC'),
  connection_id String,
  event_type LowCardinality(String),
  market_id String,
  token_id String,
  payload String CODEC(ZSTD(3))
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(received_at)
ORDER BY (event_type, received_at);

CREATE TABLE IF NOT EXISTS hydra.stream_events (
  received_at DateTime64(3, 'UTC'),
  connection_id String,
  event LowCardinality(String),
  detail String
)
ENGINE = MergeTree
ORDER BY received_at;

ALTER TABLE hydra.executable_market_states
  ADD COLUMN IF NOT EXISTS snapshot_id String,
  ADD COLUMN IF NOT EXISTS received_at DateTime64(3, 'UTC'),
  ADD COLUMN IF NOT EXISTS source LowCardinality(String);
