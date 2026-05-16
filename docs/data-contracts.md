# Data Contracts

Hydra data should move through typed contracts:

- `RawEventEnvelope` records what was observed and where the raw payload was stored.
- `CanonicalMarket` records normalized market metadata.
- `OrderBookSnapshot` records normalized CLOB depth.
- `ExecutableMarketState` records bid, ask, midpoint, spread, and size-adjusted fill prices.
- `SourceEvent` records parsed authoritative-source documents.
- `MarketSourceLink` records deterministic source-to-market link evidence.
- `ParsedRule` records machine-readable market rules and parser confidence.
- `MarketSignal` records evidence-backed strategy output.
- `OrderIntent` records paper or future live order intent.
