"""`hydra run`: the end-to-end paper pipeline for one domain.

Each cycle chains:

    domain markets (Gamma, pinned tags) -> parsed rules
    -> books for every candidate token (live WebSocket cache, REST fallback) -> ClickHouse
    -> per-item source extraction (new items only) -> source/market links
    -> source-reaction signals -> rule-based paper intents
    -> neg-risk basket scan (fees, depth, rule-risk flags) -> basket paper intents
    -> latency-aware fill simulation + attribution once the mark horizon has elapsed
    -> replay windows referencing ClickHouse snapshot ids

Everything is paper: intents are simulated against recorded books. There is no order entry.
"""

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

from hydra_contracts.linker import link_source_event_to_markets
from hydra_contracts.parser import parse_market_rules
from hydra_core.config import get_settings
from hydra_domains.config import load_domain_config
from hydra_domains.matcher import filter_domain_markets
from hydra_execution.intents import create_paper_order_intent
from hydra_polymarket.clob import ClobClient, compute_executable_market_state, normalize_clob_book
from hydra_polymarket.gamma import GammaClient, normalize_gamma_event, normalize_gamma_market
from hydra_polymarket.websocket import (
    MarketStream,
    MarketStreamProcessor,
    clickhouse_sink,
    run_stream_in_thread,
)
from hydra_replay.execution_model import (
    DEFAULT_HORIZON,
    DEFAULT_LATENCY,
    LATENCY_GRID,
    BookAt,
    clickhouse_book_at,
    replay_intent,
)
from hydra_replay.timeline import build_replay_window
from hydra_risk.fees import market_fee_rate
from hydra_schemas.books import OrderBookSnapshot
from hydra_schemas.discrepancies import Discrepancy
from hydra_schemas.domains import DomainMarketCandidate
from hydra_schemas.events import RawEventEnvelope
from hydra_schemas.markets import CanonicalMarket, MarketEvent
from hydra_schemas.signals import MarketSignal
from hydra_signals.baskets import scan_neg_risk_event
from hydra_signals.source_reaction import build_source_reaction_signal
from hydra_storage.clickhouse import ClickHouseStore
from hydra_storage.factory import open_clickhouse, open_metadata_store, open_object_store
from hydra_storage.metadata import MetadataStore
from services.collectors.domain_source_events import collect_domain_source_events

logger = logging.getLogger("hydra.pipeline")


@dataclass
class PipelineConfig:
    domain_id: str = "policy_regulatory_business"
    metadata_backend: str | None = None
    duration_seconds: float = 0.0  # 0 = a single cycle
    cycle_seconds: float = 60.0
    stream: bool = True
    max_stream_tokens: int = 200
    max_domain_markets: int = 60
    market_pages: int = 2
    scan_events: int = 25
    max_event_legs: int = 12
    paper_size: float = 25.0
    min_link_score: float = 0.3
    max_spread: float = 0.06
    limit_slippage_bps: int = 200
    latency_seconds: float = DEFAULT_LATENCY
    latencies: tuple[float, ...] = LATENCY_GRID
    horizon_seconds: float = DEFAULT_HORIZON
    fetch_item_pages: int = 0
    # Only items published this recently (relative to receipt) may trigger signals; older
    # feed history is linked for context but never traded on.
    source_lookback_hours: float = 24.0
    follow_min_notional: float = 500.0
    follow_per_cycle: int = 5
    max_links_per_source: int = 3
    use_clickhouse: bool = True


@dataclass
class CycleStats:
    cycle: int
    started_at: str
    candidates: int = 0
    parsed_rules: int = 0
    books: int = 0
    new_source_events: int = 0
    new_links: int = 0
    new_signals: int = 0
    new_intents: int = 0
    events_scanned: int = 0
    discrepancies: int = 0
    executable_discrepancies: int = 0
    attributed_intents: int = 0
    errors: list[str] = field(default_factory=list)


class Pipeline:
    def __init__(
        self,
        config: PipelineConfig,
        *,
        store: MetadataStore | None = None,
        clickhouse: ClickHouseStore | None = None,
        gamma: GammaClient | None = None,
        clob: ClobClient | None = None,
        book_at: BookAt | None = None,
    ) -> None:
        settings = get_settings()
        self.config = config
        self.domain = load_domain_config(config.domain_id)
        self.store = store or open_metadata_store(config.metadata_backend)
        self.clickhouse = clickhouse or (open_clickhouse() if config.use_clickhouse else None)
        self.gamma = gamma or GammaClient(
            base_url=settings.gamma_base_url, timeout_seconds=settings.request_timeout_seconds
        )
        self.clob = clob or ClobClient(
            base_url=settings.clob_base_url, timeout_seconds=settings.request_timeout_seconds
        )
        self.book_at = book_at or (clickhouse_book_at(self.clickhouse) if self.clickhouse else None)
        self.raw_store = open_object_store()
        self.run_id = uuid4().hex[:12]
        self.candidates: list[DomainMarketCandidate] = []
        self.events: list[MarketEvent] = []
        self.processor: MarketStreamProcessor | None = None
        self._stop_stream = None
        self.cycles: list[CycleStats] = []
        self._flow_cursor: datetime | None = None
        self.stream_stats: dict[str, Any] = {}

    # Discovery -------------------------------------------------------------------------
    def refresh_markets(self, stats: CycleStats) -> None:
        payloads: list[dict[str, Any]] = []
        tag_ids = self.domain.gamma_tag_ids or [None]
        for tag_id in tag_ids:
            for page in range(self.config.market_pages):
                batch = self.gamma.list_markets(
                    limit=100,
                    offset=page * 100,
                    tag_id=tag_id,
                    order="volume24hr",
                    ascending=False,
                )
                payloads.extend(batch)
                if len(batch) < 100:
                    break
        seen: dict[str, dict[str, Any]] = {}
        for payload in payloads:
            seen.setdefault(str(payload.get("id")), payload)
        markets = [normalize_gamma_market(payload) for payload in seen.values()]
        candidates = [
            candidate
            for candidate in filter_domain_markets(markets, self.domain)
            if candidate.market.tradable
        ][: self.config.max_domain_markets]
        for candidate in candidates:
            stored = self.raw_store.put_json(
                source=f"polymarket/gamma/domains/{self.domain.domain_id}",
                payload=candidate.market.raw_payload,
            )
            envelope = RawEventEnvelope.from_stored_payload(
                source="polymarket.gamma.markets",
                source_type="domain_market_metadata",
                source_url=get_settings().gamma_base_url,
                stored_payload=stored,
                metadata={"collector": "pipeline", "domain_id": self.domain.domain_id},
            )
            candidate.market.raw_event_id = envelope.event_id
            self.store.save_raw_event(envelope)
            self.store.save_canonical_market(candidate.market)
            self.store.save_domain_market_candidate(candidate)
            if self.store.save_parsed_rule(parse_market_rules(candidate.market)):
                stats.parsed_rules += 1
        self.candidates = candidates
        stats.candidates = len(candidates)

    def refresh_events(self) -> None:
        events: list[MarketEvent] = []
        seen: set[str] = set()
        filters = [{"tag_id": tag_id} for tag_id in self.domain.gamma_tag_ids] + [{}]
        for extra in filters:
            for payload in self.gamma.iter_events(pages=2, page_size=50, **extra):
                event = normalize_gamma_event(payload)
                tradable = [market for market in event.markets if market.tradable]
                if (
                    event.neg_risk
                    and event.event_id not in seen
                    and 2 <= len(tradable) <= self.config.max_event_legs
                ):
                    seen.add(event.event_id)
                    events.append(event)
            if len(events) >= self.config.scan_events:
                break
        self.events = events[: self.config.scan_events]
        for event in self.events:
            for market in event.markets:
                if market.tradable:
                    self.store.save_canonical_market(market)

    def tracked_tokens(self) -> list[str]:
        tokens: list[str] = []
        for candidate in self.candidates:
            tokens.extend(candidate.market.token_ids[:2])
        for event in self.events:
            for market in event.markets:
                if market.tradable:
                    tokens.extend(market.token_ids[:2])
        return list(dict.fromkeys(tokens))[: self.config.max_stream_tokens]

    # Books -----------------------------------------------------------------------------
    def start_stream(self) -> None:
        if not self.config.stream or self.clickhouse is None:
            return
        tokens = self.tracked_tokens()
        market_ids = {}
        for market in self._all_markets():
            for token in market.token_ids:
                market_ids[token] = market.condition_id or market.market_id
        self.processor = MarketStreamProcessor(
            state_size=self.config.paper_size, market_ids=market_ids
        )
        stream = MarketStream(
            tokens, processor=self.processor, sink=clickhouse_sink(self.clickhouse)
        )
        self._stream = stream
        _, self._stop_stream = run_stream_in_thread(stream)
        logger.info("market stream started for %d assets", len(tokens))

    def stop_stream(self) -> None:
        if self._stop_stream is not None:
            self._stop_stream()
            self._stop_stream = None
            self.stream_stats = asdict(self._stream.stats)

    def current_books(self, stats: CycleStats) -> dict[str, OrderBookSnapshot]:
        tokens = self.tracked_tokens()
        books: dict[str, OrderBookSnapshot] = {}
        if self.processor is not None:
            books.update(self.processor.snapshot_books(tokens))
        missing = [token for token in tokens if token not in books]
        if missing:
            received_at = datetime.now(UTC)
            fetched = [
                normalize_clob_book(payload) for payload in self.clob.get_books(token_ids=missing)
            ]
            for snapshot in fetched:
                # Treat REST books as observed at receipt so replay stays receipt-time based.
                snapshot.observed_at = received_at
                books[snapshot.token_id] = snapshot
            if self.clickhouse is not None and fetched:
                self.clickhouse.insert_book_snapshots(
                    fetched, received_at=received_at, source="rest"
                )
        stats.books = len(books)
        candidate_tokens = {
            token: candidate.market.market_id
            for candidate in self.candidates
            for token in candidate.market.token_ids[:2]
        }
        for token, market_id in candidate_tokens.items():
            book = books.get(token)
            if book is not None:
                book.market_id = market_id
                self.store.save_executable_market_state(
                    compute_executable_market_state(book, requested_size=self.config.paper_size)
                )
        return books

    # Sources, links, signals, intents --------------------------------------------------
    def source_stage(self, stats: CycleStats, books: dict[str, OrderBookSnapshot]) -> None:
        new_events = collect_domain_source_events(
            domain_id=self.domain.domain_id,
            metadata_store=self.store,
            fetch_item_pages=self.config.fetch_item_pages,
            raise_errors=False,
        )
        stats.new_source_events = len(new_events)
        markets = [candidate.market for candidate in self.candidates]
        cutoff = datetime.now(UTC) - timedelta(hours=self.config.source_lookback_hours)
        for source_event in new_events:
            published = source_event.observed_at or source_event.received_at
            fresh = published >= cutoff
            links = link_source_event_to_markets(source_event, markets)
            for link in links[: self.config.max_links_per_source]:
                if not self.store.save_market_source_link(link):
                    continue
                stats.new_links += 1
                if not fresh or link.requires_manual_review:
                    continue
                market = next(m for m in markets if m.market_id == link.market_id)
                yes_book = books.get(market.yes_token_id or "")
                state = (
                    compute_executable_market_state(yes_book, requested_size=self.config.paper_size)
                    if yes_book
                    else None
                )
                signal = build_source_reaction_signal(
                    source_event=source_event, market=market, link=link, market_state=state
                )
                signal.decision_time = datetime.now(UTC)
                if self.store.save_signal(signal):
                    stats.new_signals += 1
                self._source_reaction_policy(stats, signal, market, link.score, state)

    def _source_reaction_policy(self, stats, signal, market, link_score, state) -> None:
        """Naive demo policy: buy YES at the ask when an authoritative item links strongly.

        It exists to exercise the paper loop end to end; it is not a claimed edge.
        """
        if (
            link_score < self.config.min_link_score
            or state is None
            or state.best_ask is None
            or state.spread is None
            or state.spread > self.config.max_spread
            or not market.yes_token_id
        ):
            return
        intent = create_paper_order_intent(
            signal=signal,
            token_id=market.yes_token_id,
            side="buy",
            price=state.best_ask,
            size=self.config.paper_size,
            max_slippage_bps=self.config.limit_slippage_bps,
        )
        intent.strategy = "source_reaction"
        intent.decision_time = signal.decision_time
        if self.store.save_order_intent(intent):
            stats.new_intents += 1

    def flow_stage(self, stats: CycleStats) -> None:
        """Demo strategy: follow large taker BUY prints seen on the WebSocket.

        Decision time is the local receipt time of the print, so the latency sweep measures
        exactly how fast the follow would have needed to be. A research probe, not an edge.
        """
        if self.clickhouse is None or self.processor is None:
            return
        since = self._flow_cursor or datetime.now(UTC) - timedelta(
            seconds=self.config.cycle_seconds
        )
        rows = self.clickhouse.select_json_each_row(
            """
            SELECT received_at, token_id, price, size, side, transaction_hash
            FROM hydra.last_trades
            WHERE received_at > {since:DateTime64(3, 'UTC')}
              AND upper(side) = 'BUY'
              AND price BETWEEN 0.05 AND 0.95
              AND price * size >= {min_notional:Float64}
            ORDER BY price * size DESC
            LIMIT {limit:UInt32}
            """,
            {
                "since": since.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "min_notional": self.config.follow_min_notional,
                "limit": self.config.follow_per_cycle,
            },
        )
        self._flow_cursor = datetime.now(UTC)
        token_market = {
            token: market.market_id for market in self._all_markets() for token in market.token_ids
        }
        for row in rows:
            market_id = token_market.get(row["token_id"])
            if market_id is None:
                continue
            decided = datetime.fromisoformat(row["received_at"]).replace(tzinfo=UTC)
            signal = MarketSignal(
                signal_id=str(
                    uuid5(NAMESPACE_URL, f"print:{row['token_id']}:{row['transaction_hash']}")
                ),
                strategy="large_print_follow",
                market_id=market_id,
                decision_time=decided,
                generated_at=decided,
                direction="buy",
                confidence=0.1,
                uncertainty_reason=f"follows a {row['price'] * row['size']:.0f} USDC taker buy",
                recommended_action="paper_follow",
            )
            if self.store.save_signal(signal):
                stats.new_signals += 1
            intent = create_paper_order_intent(
                signal=signal,
                token_id=row["token_id"],
                side="buy",
                price=min(0.99, row["price"]),
                size=self.config.paper_size,
                max_slippage_bps=self.config.limit_slippage_bps,
            )
            intent.strategy = "large_print_follow"
            intent.decision_time = decided
            if self.store.save_order_intent(intent):
                stats.new_intents += 1

    def scan_stage(self, stats: CycleStats, books: dict[str, OrderBookSnapshot]) -> None:
        rules = {rule.market_id: rule for rule in self.store.list_parsed_rules()}
        now = datetime.now(UTC)
        for event in self.events:
            found, quote = scan_neg_risk_event(event, books, parsed_rules=rules, now=now)
            stats.events_scanned += 1
            self.store.save_basket_quote(quote)
            for discrepancy in found:
                self.store.save_discrepancy(discrepancy)
                stats.discrepancies += 1
                if discrepancy.executable:
                    stats.executable_discrepancies += 1
                    self._basket_intents(stats, discrepancy, now)

    def _basket_intents(self, stats: CycleStats, discrepancy: Discrepancy, now: datetime) -> None:
        signal = MarketSignal(
            signal_id=str(uuid5(NAMESPACE_URL, f"basket-signal:{discrepancy.discrepancy_id}")),
            strategy="neg_risk_basket",
            market_id=discrepancy.market_ids[0],
            decision_time=now,
            confidence=1.0,
            expected_value_after_costs=discrepancy.net_profit,
            fees_estimate=discrepancy.fees_total,
            recommended_action="paper_basket",
            uncertainty_reason=", ".join(discrepancy.rule_risk_flags) or None,
        )
        if self.store.save_signal(signal):
            stats.new_signals += 1
        size = min(discrepancy.size, self.config.paper_size * 4)
        for leg in discrepancy.legs:
            if leg.fill_price is None:
                continue
            intent = create_paper_order_intent(
                signal=signal.model_copy(update={"market_id": leg.market_id}),
                token_id=leg.token_id,
                side=leg.side,
                price=leg.fill_price,
                size=size,
                max_slippage_bps=self.config.limit_slippage_bps,
            )
            intent.strategy = "neg_risk_basket"
            intent.decision_time = now
            intent.evidence_ids.append(discrepancy.discrepancy_id)
            if self.store.save_order_intent(intent):
                stats.new_intents += 1

    # Simulation + attribution ----------------------------------------------------------
    def attribution_stage(self, stats: CycleStats, *, final: bool = False) -> None:
        if self.book_at is None:
            return
        now = datetime.now(UTC)
        attributed = {
            fill.intent_id
            for fill in self.store.list_simulated_fills()
            if fill.scenario == "primary"
        }
        markets = {market.market_id: market for market in self.store.list_canonical_markets()}
        for intent in self.store.list_order_intents():
            if intent.intent_id in attributed:
                continue
            decided = intent.decision_time or intent.created_at
            ready = decided + timedelta(seconds=self.config.horizon_seconds) <= now
            if not ready and not final:
                continue
            market = markets.get(intent.market_id)
            settlement = None
            if market is not None and market.settlement_prices:
                settlement = market.settlement_prices.get(intent.token_id)
            results = replay_intent(
                intent,
                decision_time=decided,
                book_at=self.book_at,
                fee_rate=market_fee_rate(market) if market else 0.05,
                strategy=intent.strategy,
                latencies=self.config.latencies,
                primary_latency=self.config.latency_seconds,
                horizon_seconds=self.config.horizon_seconds,
                settlement_price=settlement,
            )
            for result in results:
                self.store.save_simulated_fill(result.fill)
                self.store.save_fill_attribution(result.attribution)
            stats.attributed_intents += 1
            self._save_replay_window(intent, decided, markets.get(intent.market_id))

    def _save_replay_window(self, intent, decided: datetime, market: CanonicalMarket | None):
        if market is None:
            return
        signals = [
            signal
            for signal in self.store.list_signals()
            if signal.signal_id in intent.evidence_ids
        ]
        source_ids = {source for signal in signals for source in signal.source_event_ids}
        sources = [
            event
            for event in self.store.list_source_events()
            if event.source_event_id in source_ids
        ]
        states = []
        if self.book_at is not None:
            for offset in (0.0, *self.config.latencies, self.config.horizon_seconds):
                book = self.book_at(intent.token_id, decided + timedelta(seconds=offset))
                if book is not None:
                    book.market_id = intent.market_id
                    states.append(compute_executable_market_state(book, requested_size=intent.size))
        unique_states = {state.snapshot_id: state for state in states}.values()
        window = build_replay_window(
            market=market,
            source_events=sources,
            market_states=list(unique_states),
            links=[
                link
                for link in self.store.list_market_source_links()
                if link.market_id == market.market_id and link.source_event_id in source_ids
            ],
            signals=signals,
            paper_intents=[intent],
        )
        self.store.save_replay_window(window)

    # Driver ----------------------------------------------------------------------------
    def _all_markets(self) -> list[CanonicalMarket]:
        markets = [candidate.market for candidate in self.candidates]
        markets.extend(market for event in self.events for market in event.markets)
        return markets

    def _stage(self, stats: CycleStats, name: str, func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - one failing stage must not end a live run
            logger.exception("stage %s failed", name)
            stats.errors.append(f"{name}: {type(exc).__name__}: {exc}")
            return None

    def run_cycle(self, cycle: int, *, refresh: bool, final: bool = False) -> CycleStats:
        stats = CycleStats(cycle=cycle, started_at=datetime.now(UTC).isoformat())
        if refresh:
            self._stage(stats, "markets", self.refresh_markets, stats)
            self._stage(stats, "events", self.refresh_events)
        else:
            stats.candidates = len(self.candidates)
        books = self._stage(stats, "books", self.current_books, stats) or {}
        self._stage(stats, "sources", self.source_stage, stats, books)
        self._stage(stats, "scan", self.scan_stage, stats, books)
        self._stage(stats, "flow", self.flow_stage, stats)
        self._stage(stats, "attribution", self.attribution_stage, stats, final=final)
        self.cycles.append(stats)
        logger.info("cycle %s", json.dumps(asdict(stats)))
        return stats

    def run(self) -> dict[str, Any]:
        started = time.monotonic()
        started_at = datetime.now(UTC)
        first = self.run_cycle(0, refresh=True, final=self.config.duration_seconds <= 0)
        if self.config.duration_seconds > 0:
            self.start_stream()
            cycle = 1
            try:
                while time.monotonic() - started < self.config.duration_seconds:
                    time.sleep(
                        min(
                            self.config.cycle_seconds,
                            max(0.0, self.config.duration_seconds - (time.monotonic() - started)),
                        )
                    )
                    self.run_cycle(cycle, refresh=cycle % 10 == 0)
                    cycle += 1
            finally:
                self.stop_stream()
            self.run_cycle(cycle, refresh=False, final=True)
        del first
        return self.write_summary(started_at)

    def write_summary(self, started_at: datetime) -> dict[str, Any]:
        summary: dict[str, Any] = {
            "run_id": self.run_id,
            "domain_id": self.domain.domain_id,
            "metadata_backend": self.store.backend,
            "started_at": started_at.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "config": {
                key: value if not isinstance(value, tuple) else list(value)
                for key, value in asdict(self.config).items()
            },
            "cycles": [asdict(stats) for stats in self.cycles],
            "stream": self.stream_stats,
            "metadata_counts": self.store.count_records(),
        }
        if self.clickhouse is not None:
            try:
                summary["clickhouse_counts"] = self.clickhouse.table_counts()
            except Exception as exc:  # noqa: BLE001
                summary["clickhouse_counts"] = {"error": str(exc)}
        out_dir = Path(get_settings().data_dir) / "runs"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{self.run_id}.json").write_text(json.dumps(summary, indent=2, default=str))
        return summary
