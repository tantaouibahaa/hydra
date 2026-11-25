import json
from pathlib import Path

from pydantic import BaseModel

from hydra_schemas.books import ExecutableMarketState, OrderBookSnapshot
from hydra_schemas.domains import DomainMarketCandidate
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.execution import FillAttribution, OrderIntent, SimulatedFill
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent
from hydra_schemas.trades import HolderPosition, MarketTrade


class LocalMetadataStore:
    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def save_raw_event(self, event: RawEventEnvelope) -> None:
        self._append_model("raw_events.jsonl", event)

    def save_canonical_market(self, market: CanonicalMarket) -> None:
        self._append_model("canonical_markets.jsonl", market)

    def save_book_snapshot(self, snapshot: OrderBookSnapshot) -> None:
        self._append_model("book_snapshots.jsonl", snapshot)

    def save_executable_market_state(self, state: ExecutableMarketState) -> None:
        self._append_model("executable_market_states.jsonl", state)

    def save_source_event(self, event: SourceEvent) -> None:
        self._append_model("source_events.jsonl", event)

    def save_market_source_link(self, link: MarketSourceLink) -> None:
        self._append_model("market_source_links.jsonl", link)

    def save_signal(self, signal: MarketSignal) -> None:
        self._append_model("signals.jsonl", signal)

    def save_order_intent(self, intent: OrderIntent) -> None:
        self._append_model("order_intents.jsonl", intent)

    def save_simulated_fill(self, fill: SimulatedFill) -> None:
        self._append_model("simulated_fills.jsonl", fill)

    def save_fill_attribution(self, attribution: FillAttribution) -> None:
        self._append_model("fill_attributions.jsonl", attribution)

    def save_trade(self, trade: MarketTrade) -> None:
        self._append_model("trades.jsonl", trade)

    def save_holder_position(self, holder: HolderPosition) -> None:
        self._append_model("holders.jsonl", holder)

    def save_domain_market_candidate(self, candidate: DomainMarketCandidate) -> None:
        self._append_model("domain_market_candidates.jsonl", candidate)

    def _append_model(self, filename: str, model: BaseModel) -> None:
        target = self.root_dir / filename
        with target.open("a", encoding="utf-8") as handle:
            handle.write(model.model_dump_json())
            handle.write("\n")

    def read_jsonl(self, filename: str) -> list[dict]:
        target = self.root_dir / filename
        if not target.exists():
            return []
        return [json.loads(line) for line in target.read_text().splitlines() if line.strip()]

    def list_canonical_markets(self) -> list[CanonicalMarket]:
        return [
            CanonicalMarket.model_validate(row)
            for row in self.read_jsonl("canonical_markets.jsonl")
        ]

    def list_source_events(self) -> list[SourceEvent]:
        return [SourceEvent.model_validate(row) for row in self.read_jsonl("source_events.jsonl")]

    def list_executable_market_states(self) -> list[ExecutableMarketState]:
        return [
            ExecutableMarketState.model_validate(row)
            for row in self.read_jsonl("executable_market_states.jsonl")
        ]

    def list_market_source_links(self) -> list[MarketSourceLink]:
        return [
            MarketSourceLink.model_validate(row)
            for row in self.read_jsonl("market_source_links.jsonl")
        ]

    def list_signals(self) -> list[MarketSignal]:
        return [MarketSignal.model_validate(row) for row in self.read_jsonl("signals.jsonl")]

    def list_order_intents(self) -> list[OrderIntent]:
        return [OrderIntent.model_validate(row) for row in self.read_jsonl("order_intents.jsonl")]

    def list_simulated_fills(self) -> list[SimulatedFill]:
        return [
            SimulatedFill.model_validate(row) for row in self.read_jsonl("simulated_fills.jsonl")
        ]

    def list_fill_attributions(self) -> list[FillAttribution]:
        return [
            FillAttribution.model_validate(row)
            for row in self.read_jsonl("fill_attributions.jsonl")
        ]

    def list_domain_market_candidates(self) -> list[DomainMarketCandidate]:
        return [
            DomainMarketCandidate.model_validate(row)
            for row in self.read_jsonl("domain_market_candidates.jsonl")
        ]
