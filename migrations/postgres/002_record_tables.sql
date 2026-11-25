-- Every remaining metadata record type: indexable key columns plus the full typed
-- document as JSONB. Writers upsert on record_key, so re-runs are idempotent.

CREATE TABLE IF NOT EXISTS book_snapshots (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_book_snapshots_market ON book_snapshots(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS executable_market_states (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_executable_market_states_market ON executable_market_states(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS source_events (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_source_events_market ON source_events(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS market_source_links (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_market_source_links_market ON market_source_links(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS signals (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_signals_market ON signals(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS order_intents (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_order_intents_market ON order_intents(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS simulated_fills (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_simulated_fills_market ON simulated_fills(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS fill_attributions (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_fill_attributions_market ON fill_attributions(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS trades (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_trades_market ON trades(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS holders (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_holders_market ON holders(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS domain_market_candidates (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_domain_market_candidates_market ON domain_market_candidates(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS discrepancies (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_discrepancies_market ON discrepancies(market_id, recorded_at);

CREATE TABLE IF NOT EXISTS replay_windows (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_replay_windows_market ON replay_windows(market_id, recorded_at);
