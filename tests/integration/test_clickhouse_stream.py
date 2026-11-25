from datetime import UTC, datetime, timedelta
from pathlib import Path

from hydra_polymarket.websocket import MarketStreamProcessor, StreamRows, clickhouse_sink
from hydra_storage.migrations import apply_clickhouse_migrations

FIXTURE = Path("tests/fixtures/polymarket/ws_market_messages.jsonl")
YES = "111662129652828266889360374468657435151479595863413519836161861837506140152890"
T0 = datetime(2026, 11, 25, 19, 0, tzinfo=UTC)


def test_clickhouse_migrations_are_tracked(clickhouse_store) -> None:
    assert apply_clickhouse_migrations(clickhouse_store) == []


def test_stream_rows_land_in_clickhouse_and_replay_as_of(clickhouse_store) -> None:
    processor = MarketStreamProcessor(state_size=10)
    messages = FIXTURE.read_text().splitlines()
    rows = StreamRows()
    rows.extend(processor.handle_text(messages[0], received_at=T0))
    rows.extend(processor.handle_text(messages[1], received_at=T0 + timedelta(seconds=2)))
    rows.extend(processor.flush_dirty(received_at=T0 + timedelta(seconds=3)))
    for text in messages[2:]:
        rows.extend(processor.handle_text(text, received_at=T0 + timedelta(seconds=4)))

    written = clickhouse_sink(clickhouse_store)(rows)

    counts = clickhouse_store.table_counts()
    assert written == len(rows)
    assert counts["book_snapshots"] == 4
    assert counts["book_deltas"] == 2
    assert counts["executable_market_states"] == 4
    assert counts["last_trades"] == 1
    assert counts["tick_size_changes"] == 1
    assert counts["raw_ws_messages"] == 5

    assert clickhouse_store.book_as_of(YES, T0 - timedelta(seconds=1)) is None
    first = clickhouse_store.book_as_of(YES, T0 + timedelta(seconds=1))
    later = clickhouse_store.book_as_of(YES, T0 + timedelta(seconds=10))
    assert first is not None and later is not None
    size_at_90 = {level.price: level.size for level in later.bids}[0.9]
    assert size_at_90 == 88024.1
    assert {level.price: level.size for level in first.bids}[0.9] != size_at_90

    batch = clickhouse_store.books_as_of(
        [
            ("before", YES, T0 - timedelta(seconds=1)),
            ("t1", YES, T0 + timedelta(seconds=1)),
            ("t10", YES, T0 + timedelta(seconds=10)),
        ]
    )
    assert batch["before"] is None
    assert batch["t1"].snapshot_id == first.snapshot_id
    assert batch["t10"].snapshot_id == later.snapshot_id

    latest = clickhouse_store.latest_books([YES])
    assert latest[YES].snapshot_id == later.snapshot_id
    series = clickhouse_store.book_series(YES, T0, T0 + timedelta(minutes=1))
    assert [row["mid"] for row in series] == [0.935, 0.935]
