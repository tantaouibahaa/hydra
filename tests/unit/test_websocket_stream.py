import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from hydra_polymarket.websocket import MarketStream, MarketStreamProcessor, StreamRows

FIXTURE = Path("tests/fixtures/polymarket/ws_market_messages.jsonl")
YES = "111662129652828266889360374468657435151479595863413519836161861837506140152890"
NO = "94483965432909797688470702512207472940215538148754820061518518664128018848687"
NOW = datetime(2026, 11, 25, 19, 4, 16, tzinfo=UTC)


def _messages() -> list[str]:
    return FIXTURE.read_text().splitlines()


def test_book_message_initialises_books_and_emits_snapshots() -> None:
    processor = MarketStreamProcessor(state_size=10)

    rows = processor.handle_text(_messages()[0], received_at=NOW, connection_id="c1")

    assert len(rows.snapshots) == 2
    assert len(rows.states) == 2
    assert len(rows.raw) == 2
    yes = next(row for row in rows.snapshots if row["token_id"] == YES)
    assert yes["best_bid"] == 0.93
    assert yes["best_ask"] == 0.94
    assert yes["source"] == "ws_book"
    assert yes["received_at"] == "2026-11-25 19:04:16.000"
    assert yes["bid_prices"] == sorted(yes["bid_prices"], reverse=True)


def test_price_change_updates_levels_and_snapshots_on_flush() -> None:
    processor = MarketStreamProcessor(state_size=10)
    processor.handle_text(_messages()[0], received_at=NOW)

    rows = processor.handle_text(_messages()[1], received_at=NOW)

    assert {row["token_id"] for row in rows.deltas} == {YES, NO}
    assert rows.snapshots == []  # deltas are coalesced until the next flush
    assert processor.books[YES].bids[0.9] == 88024.1
    flushed = processor.flush_dirty(received_at=NOW)
    assert {row["source"] for row in flushed.snapshots} == {"ws_delta"}
    assert processor.flush_dirty(received_at=NOW).snapshots == []


def test_zero_size_removes_level() -> None:
    processor = MarketStreamProcessor()
    processor.handle_text(_messages()[0], received_at=NOW)
    change = {
        "event_type": "price_change",
        "market": "0x8a",
        "timestamp": "1795633456848",
        "price_changes": [{"asset_id": YES, "price": "0.93", "size": "0", "side": "BUY"}],
    }

    processor.handle_text(json.dumps(change), received_at=NOW)

    assert 0.93 not in processor.books[YES].bids


def test_trade_tick_and_heartbeat_messages() -> None:
    processor = MarketStreamProcessor()
    rows = StreamRows()
    for text in _messages():
        rows.extend(processor.handle_text(text, received_at=NOW))

    assert len(rows.trades) == 1
    assert rows.trades[0]["price"] > 0
    assert rows.ticks[0]["new_tick_size"] == 0.001
    assert processor.books[YES].tick_size == 0.001
    assert processor.message_counts["book"] == 2
    assert "PONG" not in json.dumps(rows.raw)


class _FakeSocket:
    def __init__(self, script: list[str]) -> None:
        self.script = list(script)
        self.sent: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send(self, text: str) -> None:
        self.sent.append(text)

    async def recv(self) -> str:
        if self.script:
            return self.script.pop(0)
        await asyncio.sleep(3600)
        return ""


def test_stream_reconnects_after_failure_and_resubscribes() -> None:
    sockets: list[_FakeSocket] = []
    attempts = {"n": 0}

    def connect(url, **kwargs):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise ConnectionError("simulated drop")
        socket = _FakeSocket(_messages())
        sockets.append(socket)
        return socket

    written: list[StreamRows] = []

    def sink(rows: StreamRows) -> int:
        written.append(rows)
        return len(rows)

    stream = MarketStream(
        [YES, NO],
        processor=MarketStreamProcessor(),
        sink=sink,
        connect=connect,
        ping_interval=0.05,
        flush_interval=0.05,
        snapshot_interval=0.05,
        max_backoff=0.01,
    )
    stats = asyncio.run(stream.run(duration=1.5))

    assert stats.errors == 1
    assert stats.connects == 1
    assert stats.reconnects >= 1
    subscription = json.loads(sockets[0].sent[0])
    assert subscription["type"] == "market"
    assert subscription["assets_ids"] == [YES, NO]
    assert "PING" in sockets[0].sent
    events = [event["event"] for rows in written for event in rows.stream_events]
    assert "error" in events and "reconnect" in events
    assert sum(len(rows.snapshots) for rows in written) >= 2


def test_stale_connection_is_dropped() -> None:
    def connect(url, **kwargs):
        return _FakeSocket([])

    stream = MarketStream(
        [YES],
        processor=MarketStreamProcessor(),
        sink=lambda rows: len(rows),
        connect=connect,
        stale_after=0.2,
        max_backoff=0.01,
    )
    stats = asyncio.run(stream.run(duration=1.0))

    assert stats.stale_disconnects >= 1
