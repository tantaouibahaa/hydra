CREATE DATABASE IF NOT EXISTS hydra;

CREATE TABLE IF NOT EXISTS hydra.book_snapshots (
  market_id String,
  token_id String,
  observed_at DateTime64(3, 'UTC'),
  best_bid Nullable(Float64),
  best_ask Nullable(Float64),
  spread Nullable(Float64),
  raw_event_id String
)
ENGINE = MergeTree
ORDER BY (market_id, token_id, observed_at);

CREATE TABLE IF NOT EXISTS hydra.executable_market_states (
  market_id String,
  token_id String,
  observed_at DateTime64(3, 'UTC'),
  best_bid Nullable(Float64),
  best_ask Nullable(Float64),
  spread Nullable(Float64),
  synthetic_midpoint Nullable(Float64),
  buy_fill_price Nullable(Float64),
  sell_fill_price Nullable(Float64),
  requested_size Float64,
  display_price_risky Bool
)
ENGINE = MergeTree
ORDER BY (market_id, token_id, observed_at);

CREATE TABLE IF NOT EXISTS hydra.trades (
  trade_id String,
  market_id String,
  token_id String,
  observed_at DateTime64(3, 'UTC'),
  price Float64,
  size Float64,
  side Nullable(String),
  raw_event_id String,
  transaction_hash Nullable(String)
)
ENGINE = MergeTree
ORDER BY (market_id, token_id, observed_at, trade_id);
