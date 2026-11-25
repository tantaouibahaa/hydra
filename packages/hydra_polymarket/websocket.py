"""Public CLOB market-channel WebSocket ingestion.

``MarketStreamProcessor`` is a pure, synchronous state machine: it turns raw market-channel
messages (``book``, ``price_change``, ``last_trade_price``, ``tick_size_change``,
``market_resolved``) into rows for ClickHouse while maintaining a local L2 book per token.
``MarketStream`` owns the network side: one connection per chunk of asset ids, the
client ``PING`` heartbeat the venue requires every 10 seconds, stale-connection detection,
and reconnect with exponential backoff (a fresh subscription re-delivers full books).

Everything here is read-only market data. There is no order entry anywhere in Hydra.
"""

import asyncio
import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from hydra_polymarket.clob import book_snapshot_id, compute_executable_market_state, parse_timestamp
from hydra_schemas.books import BookLevel, OrderBookSnapshot
from hydra_storage.clickhouse import book_snapshot_row, clickhouse_datetime64

logger = logging.getLogger(__name__)

MARKET_WS_URL = "wss://ws-subscriptions-clob.polymarket.com/ws/market"


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _ts(value: Any, fallback: datetime) -> datetime:
    return parse_timestamp(value) or fallback


@dataclass
class LocalOrderBook:
    token_id: str
    market_id: str | None = None
    bids: dict[float, float] = field(default_factory=dict)
    asks: dict[float, float] = field(default_factory=dict)
    tick_size: float | None = None
    exchange_ts: datetime | None = None
    book_hash: str | None = None
    last_trade_price: float | None = None
    initialized: bool = False

    def replace(self, bids: Iterable[dict], asks: Iterable[dict]) -> None:
        self.bids = _levels(bids)
        self.asks = _levels(asks)
        self.initialized = True

    def apply_change(self, side: str, price: float, size: float) -> None:
        book = self.bids if side.upper() == "BUY" else self.asks
        if size <= 0:
            book.pop(price, None)
        else:
            book[price] = size

    def snapshot(self, observed_at: datetime) -> OrderBookSnapshot:
        return OrderBookSnapshot(
            snapshot_id=book_snapshot_id(self.token_id, observed_at, self.book_hash),
            market_id=self.market_id,
            token_id=self.token_id,
            observed_at=observed_at,
            bids=[BookLevel(price=p, size=s) for p, s in sorted(self.bids.items(), reverse=True)],
            asks=[BookLevel(price=p, size=s) for p, s in sorted(self.asks.items())],
            tick_size=self.tick_size,
            book_hash=self.book_hash,
        )


def _levels(raw: Iterable[dict]) -> dict[float, float]:
    levels: dict[float, float] = {}
    for item in raw or []:
        price, size = _float(item.get("price")), _float(item.get("size"))
        if price is not None and size is not None and size > 0:
            levels[price] = size
    return levels


@dataclass
class StreamRows:
    raw: list[dict] = field(default_factory=list)
    snapshots: list[dict] = field(default_factory=list)
    states: list[dict] = field(default_factory=list)
    deltas: list[dict] = field(default_factory=list)
    trades: list[dict] = field(default_factory=list)
    ticks: list[dict] = field(default_factory=list)
    resolutions: list[dict] = field(default_factory=list)
    stream_events: list[dict] = field(default_factory=list)

    TABLES = {
        "raw": "raw_ws_messages",
        "snapshots": "book_snapshots",
        "states": "executable_market_states",
        "deltas": "book_deltas",
        "trades": "last_trades",
        "ticks": "tick_size_changes",
        "resolutions": "market_resolutions",
        "stream_events": "stream_events",
    }

    def extend(self, other: "StreamRows") -> None:
        for name in self.TABLES:
            getattr(self, name).extend(getattr(other, name))

    def take(self) -> "StreamRows":
        taken = StreamRows()
        for name in self.TABLES:
            setattr(taken, name, getattr(self, name))
            setattr(self, name, [])
        return taken

    def __len__(self) -> int:
        return sum(len(getattr(self, name)) for name in self.TABLES)


class MarketStreamProcessor:
    """Applies market-channel messages to local books and emits ClickHouse rows.

    Snapshots are written on every ``book`` message; tokens touched by ``price_change`` are
    marked dirty and snapshotted by ``flush_dirty`` (called on a timer), which bounds
    snapshot volume while keeping as-of replay resolution at the timer interval.
    """

    def __init__(
        self,
        *,
        state_size: float = 100.0,
        market_ids: dict[str, str] | None = None,
        keep_raw: bool = True,
    ) -> None:
        self.state_size = state_size
        self.market_ids = market_ids or {}
        self.keep_raw = keep_raw
        self.books: dict[str, LocalOrderBook] = {}
        self._dirty: set[str] = set()
        self._lock = threading.Lock()
        self.message_counts: dict[str, int] = {}

    def book(self, token_id: str) -> LocalOrderBook:
        if token_id not in self.books:
            self.books[token_id] = LocalOrderBook(
                token_id=token_id, market_id=self.market_ids.get(token_id)
            )
        return self.books[token_id]

    def handle_text(
        self, text: str, *, received_at: datetime | None = None, connection_id: str = ""
    ) -> StreamRows:
        received_at = received_at or datetime.now(UTC)
        rows = StreamRows()
        stripped = text.strip()
        if not stripped or stripped in {"PONG", "PING"}:
            return rows
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            rows.stream_events.append(
                _stream_event(received_at, connection_id, "unparsed", stripped[:500])
            )
            return rows
        messages = payload if isinstance(payload, list) else [payload]
        with self._lock:
            for message in messages:
                if isinstance(message, dict):
                    self._handle_message(message, received_at, connection_id, rows)
        return rows

    def _handle_message(
        self, message: dict, received_at: datetime, connection_id: str, rows: StreamRows
    ) -> None:
        event_type = str(message.get("event_type") or "unknown")
        self.message_counts[event_type] = self.message_counts.get(event_type, 0) + 1
        market_id = str(message.get("market") or "")
        token_id = str(message.get("asset_id") or "")
        exchange_ts = _ts(message.get("timestamp"), received_at)
        if self.keep_raw:
            rows.raw.append(
                {
                    "received_at": clickhouse_datetime64(received_at),
                    "connection_id": connection_id,
                    "event_type": event_type,
                    "market_id": market_id,
                    "token_id": token_id,
                    "payload": json.dumps(message, separators=(",", ":")),
                }
            )

        if event_type == "book" and token_id:
            book = self.book(token_id)
            book.market_id = market_id or book.market_id
            book.replace(message.get("bids") or [], message.get("asks") or [])
            book.exchange_ts = exchange_ts
            book.book_hash = message.get("hash")
            book.tick_size = _float(message.get("tick_size")) or book.tick_size
            book.last_trade_price = _float(message.get("last_trade_price"))
            self._dirty.discard(token_id)
            self._emit_snapshot(book, received_at, "ws_book", rows)
        elif event_type == "price_change":
            for change in message.get("price_changes") or []:
                change_token = str(change.get("asset_id") or "")
                price, size = _float(change.get("price")), _float(change.get("size"))
                if not change_token or price is None or size is None:
                    continue
                side = str(change.get("side") or "").upper()
                book = self.book(change_token)
                book.market_id = market_id or book.market_id
                book.apply_change(side, price, size)
                book.exchange_ts = exchange_ts
                book.book_hash = change.get("hash") or book.book_hash
                if book.initialized:
                    self._dirty.add(change_token)
                rows.deltas.append(
                    {
                        "received_at": clickhouse_datetime64(received_at),
                        "exchange_ts": clickhouse_datetime64(exchange_ts),
                        "market_id": market_id,
                        "token_id": change_token,
                        "side": side,
                        "price": price,
                        "size": size,
                        "best_bid": _float(change.get("best_bid")),
                        "best_ask": _float(change.get("best_ask")),
                        "delta_hash": str(change.get("hash") or ""),
                    }
                )
        elif event_type == "last_trade_price" and token_id:
            price = _float(message.get("price"))
            self.book(token_id).last_trade_price = price
            rows.trades.append(
                {
                    "received_at": clickhouse_datetime64(received_at),
                    "exchange_ts": clickhouse_datetime64(exchange_ts),
                    "market_id": market_id,
                    "token_id": token_id,
                    "price": price or 0.0,
                    "size": _float(message.get("size")) or 0.0,
                    "side": str(message.get("side") or ""),
                    "fee_rate_bps": _float(message.get("fee_rate_bps")),
                    "transaction_hash": str(message.get("transaction_hash") or ""),
                }
            )
        elif event_type == "tick_size_change" and token_id:
            new_tick = _float(message.get("new_tick_size"))
            self.book(token_id).tick_size = new_tick
            rows.ticks.append(
                {
                    "received_at": clickhouse_datetime64(received_at),
                    "exchange_ts": clickhouse_datetime64(exchange_ts),
                    "market_id": market_id,
                    "token_id": token_id,
                    "old_tick_size": _float(message.get("old_tick_size")),
                    "new_tick_size": new_tick,
                }
            )
        elif event_type == "market_resolved":
            rows.resolutions.append(
                {
                    "received_at": clickhouse_datetime64(received_at),
                    "market_id": market_id,
                    "winning_asset_id": str(message.get("winning_asset_id") or ""),
                    "winning_outcome": str(message.get("winning_outcome") or ""),
                }
            )

    def flush_dirty(self, *, received_at: datetime | None = None) -> StreamRows:
        received_at = received_at or datetime.now(UTC)
        rows = StreamRows()
        with self._lock:
            dirty, self._dirty = self._dirty, set()
            for token_id in sorted(dirty):
                book = self.books.get(token_id)
                if book is not None and book.initialized:
                    self._emit_snapshot(book, received_at, "ws_delta", rows)
        return rows

    def _emit_snapshot(
        self, book: LocalOrderBook, received_at: datetime, source: str, rows: StreamRows
    ) -> None:
        # Snapshot time is local receipt time so as-of replay reflects what Hydra knew.
        snapshot = book.snapshot(received_at)
        row = book_snapshot_row(snapshot, received_at=received_at, source=source)
        row["exchange_ts"] = clickhouse_datetime64(book.exchange_ts or received_at)
        rows.snapshots.append(row)
        state = compute_executable_market_state(snapshot, requested_size=self.state_size)
        rows.states.append(
            {
                "snapshot_id": snapshot.snapshot_id or "",
                "market_id": snapshot.market_id or "",
                "token_id": snapshot.token_id,
                "observed_at": clickhouse_datetime64(received_at),
                "received_at": clickhouse_datetime64(received_at),
                "source": source,
                "best_bid": state.best_bid,
                "best_ask": state.best_ask,
                "spread": state.spread,
                "synthetic_midpoint": state.synthetic_midpoint,
                "buy_fill_price": state.buy_fill_price,
                "sell_fill_price": state.sell_fill_price,
                "requested_size": state.requested_size,
                "display_price_risky": state.display_price_risky,
            }
        )

    def snapshot_books(
        self, token_ids: Iterable[str] | None = None
    ) -> dict[str, OrderBookSnapshot]:
        """Thread-safe copy of current local books, for scanners running beside the stream."""
        now = datetime.now(UTC)
        with self._lock:
            ids = list(token_ids) if token_ids is not None else list(self.books)
            return {
                token_id: self.books[token_id].snapshot(now)
                for token_id in ids
                if token_id in self.books and self.books[token_id].initialized
            }


def _stream_event(received_at: datetime, connection_id: str, event: str, detail: str) -> dict:
    return {
        "received_at": clickhouse_datetime64(received_at),
        "connection_id": connection_id,
        "event": event,
        "detail": detail,
    }


@dataclass
class StreamStats:
    messages: int = 0
    connects: int = 0
    reconnects: int = 0
    stale_disconnects: int = 0
    errors: int = 0
    rows_written: int = 0
    flushes: int = 0


class MarketStream:
    """Resilient market-channel client. ``sink`` receives batches of ``StreamRows``."""

    def __init__(
        self,
        token_ids: list[str],
        *,
        processor: MarketStreamProcessor,
        sink: Callable[[StreamRows], int],
        url: str = MARKET_WS_URL,
        chunk_size: int = 200,
        ping_interval: float = 10.0,
        stale_after: float = 60.0,
        snapshot_interval: float = 1.0,
        flush_interval: float = 2.0,
        max_backoff: float = 30.0,
        custom_features: bool = True,
        connect: Callable[..., Any] | None = None,
    ) -> None:
        self.token_ids = list(dict.fromkeys(token_ids))
        self.processor = processor
        self.sink = sink
        self.url = url
        self.chunk_size = chunk_size
        self.ping_interval = ping_interval
        self.stale_after = stale_after
        self.snapshot_interval = snapshot_interval
        self.flush_interval = flush_interval
        self.max_backoff = max_backoff
        self.custom_features = custom_features
        self._connect = connect
        self.stats = StreamStats()
        self._buffer = StreamRows()
        self._buffer_lock = threading.Lock()
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def run(self, *, duration: float | None = None) -> StreamStats:
        if not self.token_ids:
            raise ValueError("no token ids to stream")
        self._stop = asyncio.Event()
        chunks = [
            self.token_ids[start : start + self.chunk_size]
            for start in range(0, len(self.token_ids), self.chunk_size)
        ]
        tasks = [asyncio.create_task(self._connection_loop(chunk)) for chunk in chunks]
        tasks.append(asyncio.create_task(self._snapshot_loop()))
        tasks.append(asyncio.create_task(self._flush_loop()))
        try:
            if duration is not None:
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=duration)
                except TimeoutError:
                    pass
            else:
                await self._stop.wait()
        finally:
            self._stop.set()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self._buffer.extend(self.processor.flush_dirty())
            self._flush()
        return self.stats

    def _record(self, rows: StreamRows) -> None:
        if len(rows):
            with self._buffer_lock:
                self._buffer.extend(rows)

    def _flush(self) -> None:
        with self._buffer_lock:
            batch = self._buffer.take()
        if not len(batch):
            return
        try:
            self.stats.rows_written += self.sink(batch)
            self.stats.flushes += 1
        except Exception:  # noqa: BLE001 - keep streaming; the batch is retried next flush
            self.stats.errors += 1
            logger.exception("stream sink flush failed; retrying next interval")
            with self._buffer_lock:
                batch.extend(self._buffer)
                self._buffer = batch

    async def _snapshot_loop(self) -> None:
        while not self._stop.is_set():
            await asyncio.sleep(self.snapshot_interval)
            self._record(self.processor.flush_dirty())

    async def _flush_loop(self) -> None:
        while not self._stop.is_set():
            await asyncio.sleep(self.flush_interval)
            await asyncio.to_thread(self._flush)

    async def _connection_loop(self, token_ids: list[str]) -> None:
        backoff = 1.0
        attempt = 0
        while not self._stop.is_set():
            connection_id = uuid.uuid4().hex[:12]
            attempt += 1
            try:
                await self._run_connection(token_ids, connection_id, reconnect=attempt > 1)
                backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - any network failure triggers reconnect
                self.stats.errors += 1
                self._record(
                    _stream_rows_event(connection_id, "error", f"{type(exc).__name__}: {exc}")
                )
                logger.warning("market stream connection error: %s", exc)
            if self._stop.is_set():
                break
            self.stats.reconnects += 1
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, self.max_backoff)

    async def _run_connection(self, token_ids: list[str], connection_id: str, reconnect: bool):
        connect = self._connect
        if connect is None:
            import websockets

            connect = websockets.connect
        async with connect(self.url, ping_interval=None, max_size=None) as websocket:
            self.stats.connects += 1
            await websocket.send(
                json.dumps(
                    {
                        "assets_ids": token_ids,
                        "type": "market",
                        "custom_feature_enabled": self.custom_features,
                    }
                )
            )
            self._record(
                _stream_rows_event(
                    connection_id,
                    "reconnect" if reconnect else "connect",
                    f"{len(token_ids)} assets",
                )
            )
            last_message = time.monotonic()
            last_ping = time.monotonic()
            recv_timeout = min(1.0, self.ping_interval / 2, self.stale_after / 2)
            while not self._stop.is_set():
                now = time.monotonic()
                if now - last_ping >= self.ping_interval:
                    await websocket.send("PING")
                    last_ping = now
                if now - last_message > self.stale_after:
                    self.stats.stale_disconnects += 1
                    self._record(
                        _stream_rows_event(
                            connection_id, "stale", f"no data for {self.stale_after:.0f}s"
                        )
                    )
                    return
                try:
                    text = await asyncio.wait_for(websocket.recv(), timeout=recv_timeout)
                except TimeoutError:
                    continue
                last_message = time.monotonic()
                if isinstance(text, bytes):
                    text = text.decode("utf-8", "replace")
                self.stats.messages += 1
                self._record(self.processor.handle_text(text, connection_id=connection_id))


def _stream_rows_event(connection_id: str, event: str, detail: str) -> StreamRows:
    rows = StreamRows()
    rows.stream_events.append(_stream_event(datetime.now(UTC), connection_id, event, detail))
    return rows


def clickhouse_sink(store) -> Callable[[StreamRows], int]:
    """Build a sink that writes each StreamRows batch into the ClickHouse stream tables."""

    def write(rows: StreamRows) -> int:
        written = 0
        for attribute, table in StreamRows.TABLES.items():
            batch = getattr(rows, attribute)
            if batch:
                store.insert_rows(table, batch)
                written += len(batch)
        return written

    return write


def run_stream_in_thread(stream: MarketStream, *, duration: float | None = None):
    """Run a MarketStream on a background thread with its own event loop."""
    holder: dict[str, Any] = {}

    def target() -> None:
        loop = asyncio.new_event_loop()
        holder["loop"] = loop
        try:
            holder["stats"] = loop.run_until_complete(stream.run(duration=duration))
        finally:
            loop.close()

    thread = threading.Thread(target=target, name="hydra-market-stream", daemon=True)
    thread.start()

    def stop() -> None:
        loop = holder.get("loop")
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(stream.stop)
        thread.join(timeout=30)

    return thread, stop
