# Hydra Architecture

Hydra starts as a data and replay system.

The intended flow is:

```text
raw collectors -> raw object storage -> event envelopes -> normalization -> contract intelligence -> signals -> replay -> paper orders
```

Live execution is deliberately outside the first scaffold.

The first domain slice is deliberately narrow:

```text
policy/regulatory/business config -> Gamma market sample -> domain matcher -> candidate markets -> source/link/replay jobs
```

Configured domain sources are collected through the same `collect_html_source_event` path as ad hoc source collection, so raw payload persistence and local metadata writes stay consistent. The domain link job then links configured source events to domain market candidates before replay summaries are generated.

The current paper-only decision path is:

```text
source fixture -> SourceEvent
market fixture -> CanonicalMarket
book fixture -> ExecutableMarketState
SourceEvent + CanonicalMarket -> MarketSourceLink
MarketSourceLink + ExecutableMarketState -> review-only MarketSignal
explicit side/price/size + MarketSignal -> paper OrderIntent
```
