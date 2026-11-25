CREATE TABLE IF NOT EXISTS basket_quotes (
  record_key TEXT PRIMARY KEY,
  market_id TEXT,
  recorded_at TIMESTAMPTZ,
  payload JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_basket_quotes_recorded ON basket_quotes(recorded_at);
