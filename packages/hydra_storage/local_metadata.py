import json
from pathlib import Path

from pydantic import BaseModel

from hydra_schemas.books import ExecutableMarketState, OrderBookSnapshot
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.trades import HolderPosition, MarketTrade
from hydra_schemas.sources import SourceEvent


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

    def save_trade(self, trade: MarketTrade) -> None:
        self._append_model("trades.jsonl", trade)

    def save_holder_position(self, holder: HolderPosition) -> None:
        self._append_model("holders.jsonl", holder)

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
