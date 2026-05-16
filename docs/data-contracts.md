# Data Contracts

Hydra data should move through typed contracts:

- `RawEventEnvelope` records what was observed and where the raw payload was stored.
- `CanonicalMarket` records normalized market metadata.
- `OrderBookSnapshot` records normalized CLOB depth.
- `ExecutableMarketState` records bid, ask, midpoint, spread, and size-adjusted fill prices.
- `SourceEvent` records parsed authoritative-source documents.
- `MarketSourceLink` records deterministic source-to-market link evidence.
- `MarketTrade` records public Data API trades.
- `HolderPosition` records top-holder snapshots from the Data API.
- `DomainConfig` records the first-domain source watchlist and market selection rules.
- `DomainMarketCandidate` records why a market matched a Hydra domain.
- `DomainReplaySummary` records the local source, book, signal, and paper-intent artifacts available for one domain market.
- `ParsedRule` records machine-readable market rules and parser confidence.
- `MarketSignal` records evidence-backed strategy output.
- `OrderIntent` records paper or future live order intent.
- `SimulatedFill` records whether a paper order would fill against executable depth.
- `FillAttribution` records mark-to-market PnL against a later executable state.
- `StrategyPerformanceSummary` records strategy-level paper performance rollups.
- `ReplayWindow` records a replayable bundle of market, source, market-state, signal, and paper-intent artifacts.

Local JSONL metadata can currently reload `ReplayWindow` objects by market id through `build_replay_window_from_local_metadata`.
