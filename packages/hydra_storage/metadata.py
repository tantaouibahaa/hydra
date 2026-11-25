"""Backend-agnostic metadata store interface.

Every pipeline stage writes through this interface, so the same code path persists to local
JSONL (default, zero-dependency) or Postgres (``--metadata-backend postgres``).
"""

from abc import ABC, abstractmethod

from pydantic import BaseModel

from hydra_schemas.books import ExecutableMarketState, OrderBookSnapshot
from hydra_schemas.discrepancies import Discrepancy
from hydra_schemas.domains import DomainMarketCandidate
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.execution import FillAttribution, OrderIntent, SimulatedFill
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.replay import ReplayWindow
from hydra_schemas.rules import ParsedRule
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent
from hydra_schemas.trades import HolderPosition, MarketTrade
from hydra_signals.baskets import BasketQuote
from hydra_storage.records import SPECS, spec_for


class MetadataStore(ABC):
    backend = "abstract"

    @abstractmethod
    def save_record(self, record_type: str, model: BaseModel) -> bool:
        """Persist one record. Returns False when an identical record already exists."""

    @abstractmethod
    def list_records(self, record_type: str) -> list:
        """Return the latest version of every record of this type, in first-seen order."""

    def get_record(self, record_type: str, key: str):
        spec = spec_for(record_type)
        for record in self.list_records(record_type):
            if spec.key(record) == key:
                return record
        return None

    def count_records(self) -> dict[str, int]:
        return {name: len(self.list_records(name)) for name in SPECS}

    def save_many(self, record_type: str, models: list[BaseModel]) -> int:
        return sum(1 for model in models if self.save_record(record_type, model))

    def close(self) -> None:
        return None

    # Typed convenience wrappers -------------------------------------------------------
    def save_raw_event(self, event: RawEventEnvelope) -> bool:
        return self.save_record("raw_events", event)

    def save_canonical_market(self, market: CanonicalMarket) -> bool:
        return self.save_record("canonical_markets", market)

    def save_parsed_rule(self, rule: ParsedRule) -> bool:
        return self.save_record("parsed_rules", rule)

    def save_book_snapshot(self, snapshot: OrderBookSnapshot) -> bool:
        return self.save_record("book_snapshots", snapshot)

    def save_executable_market_state(self, state: ExecutableMarketState) -> bool:
        return self.save_record("executable_market_states", state)

    def save_source_event(self, event: SourceEvent) -> bool:
        return self.save_record("source_events", event)

    def save_market_source_link(self, link: MarketSourceLink) -> bool:
        return self.save_record("market_source_links", link)

    def save_signal(self, signal: MarketSignal) -> bool:
        return self.save_record("signals", signal)

    def save_order_intent(self, intent: OrderIntent) -> bool:
        return self.save_record("order_intents", intent)

    def save_simulated_fill(self, fill: SimulatedFill) -> bool:
        return self.save_record("simulated_fills", fill)

    def save_fill_attribution(self, attribution: FillAttribution) -> bool:
        return self.save_record("fill_attributions", attribution)

    def save_trade(self, trade: MarketTrade) -> bool:
        return self.save_record("trades", trade)

    def save_holder_position(self, holder: HolderPosition) -> bool:
        return self.save_record("holders", holder)

    def save_domain_market_candidate(self, candidate: DomainMarketCandidate) -> bool:
        return self.save_record("domain_market_candidates", candidate)

    def save_discrepancy(self, discrepancy: Discrepancy) -> bool:
        return self.save_record("discrepancies", discrepancy)

    def save_basket_quote(self, quote: BasketQuote) -> bool:
        return self.save_record("basket_quotes", quote)

    def list_basket_quotes(self) -> list[BasketQuote]:
        return self.list_records("basket_quotes")

    def save_replay_window(self, window: ReplayWindow) -> bool:
        return self.save_record("replay_windows", window)

    def list_raw_events(self) -> list[RawEventEnvelope]:
        return self.list_records("raw_events")

    def list_canonical_markets(self) -> list[CanonicalMarket]:
        return self.list_records("canonical_markets")

    def list_parsed_rules(self) -> list[ParsedRule]:
        return self.list_records("parsed_rules")

    def list_book_snapshots(self) -> list[OrderBookSnapshot]:
        return self.list_records("book_snapshots")

    def list_executable_market_states(self) -> list[ExecutableMarketState]:
        return self.list_records("executable_market_states")

    def list_source_events(self) -> list[SourceEvent]:
        return self.list_records("source_events")

    def list_market_source_links(self) -> list[MarketSourceLink]:
        return self.list_records("market_source_links")

    def list_signals(self) -> list[MarketSignal]:
        return self.list_records("signals")

    def list_order_intents(self) -> list[OrderIntent]:
        return self.list_records("order_intents")

    def list_simulated_fills(self) -> list[SimulatedFill]:
        return self.list_records("simulated_fills")

    def list_fill_attributions(self) -> list[FillAttribution]:
        return self.list_records("fill_attributions")

    def list_trades(self) -> list[MarketTrade]:
        return self.list_records("trades")

    def list_holders(self) -> list[HolderPosition]:
        return self.list_records("holders")

    def list_domain_market_candidates(self) -> list[DomainMarketCandidate]:
        return self.list_records("domain_market_candidates")

    def list_discrepancies(self) -> list[Discrepancy]:
        return self.list_records("discrepancies")

    def list_replay_windows(self) -> list[ReplayWindow]:
        return self.list_records("replay_windows")


class NullMetadataStore(MetadataStore):
    """Discards writes; used for ``--metadata-backend none`` dry runs."""

    backend = "none"

    def save_record(self, record_type: str, model: BaseModel) -> bool:
        spec_for(record_type)
        return False

    def list_records(self, record_type: str) -> list:
        spec_for(record_type)
        return []
