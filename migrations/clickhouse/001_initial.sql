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

CREATE TABLE IF NOT EXISTS hydra.trades (
  market_id String,
  token_id String,
  observed_at DateTime64(3, 'UTC'),
  price Float64,
  size Float64,
  side Nullable(String),
  raw_event_id String
)
ENGINE = MergeTree
ORDER BY (market_id, token_id, observed_at);

