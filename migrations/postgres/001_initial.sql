CREATE TABLE IF NOT EXISTS raw_events (
  event_id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  source_type TEXT NOT NULL,
  source_url TEXT,
  received_at TIMESTAMPTZ NOT NULL,
  observed_at TIMESTAMPTZ,
  payload_hash TEXT NOT NULL,
  raw_object_path TEXT NOT NULL,
  parser_version TEXT NOT NULL,
  ingest_version TEXT NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS canonical_markets (
  market_id TEXT PRIMARY KEY,
  raw_event_id TEXT REFERENCES raw_events(event_id),
  polymarket_event_id TEXT,
  condition_id TEXT,
  token_ids TEXT[] NOT NULL DEFAULT '{}',
  slug TEXT,
  question TEXT NOT NULL,
  description TEXT,
  rules_text TEXT,
  resolution_source TEXT,
  end_time TIMESTAMPTZ,
  category TEXT,
  active BOOLEAN,
  closed BOOLEAN,
  negative_risk BOOLEAN,
  tick_size TEXT,
  fee_config JSONB NOT NULL DEFAULT '{}'::jsonb,
  taker_order_delay INTEGER,
  group_key TEXT,
  raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS parsed_rules (
  market_id TEXT PRIMARY KEY REFERENCES canonical_markets(market_id),
  parser_version TEXT NOT NULL,
  primary_source TEXT,
  resolution_deadline TEXT,
  allowed_edge_cases TEXT[] NOT NULL DEFAULT '{}',
  excluded_edge_cases TEXT[] NOT NULL DEFAULT '{}',
  regulation_time_only BOOLEAN,
  measurement_window TEXT,
  source_confidence DOUBLE PRECISION NOT NULL,
  ambiguity_flags TEXT[] NOT NULL DEFAULT '{}',
  requires_manual_review BOOLEAN NOT NULL,
  evidence TEXT[] NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_raw_events_source_received_at
  ON raw_events(source, received_at DESC);

CREATE INDEX IF NOT EXISTS idx_canonical_markets_event
  ON canonical_markets(polymarket_event_id);

