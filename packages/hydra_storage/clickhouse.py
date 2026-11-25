import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from hydra_schemas.books import BookLevel, ExecutableMarketState, OrderBookSnapshot
from hydra_schemas.trades import MarketTrade

MAX_LEVELS_PER_SIDE = 100
STREAM_TABLES = (
    "book_snapshots",
    "book_deltas",
    "executable_market_states",
    "last_trades",
    "tick_size_changes",
    "market_resolutions",
    "raw_ws_messages",
    "stream_events",
    "trades",
)


@dataclass(frozen=True)
class ClickHouseConfig:
    url: str
    database: str = "hydra"


class ClickHouseStore:
    def __init__(self, config: ClickHouseConfig) -> None:
        _validate_identifier(config.database)
        self.config = config
        self.url = config.url.rstrip("/")
        self.db = config.database
        self._client = httpx.Client(timeout=60)

    def connect_message(self) -> str:
        return "clickhouse adapter ready; apply migrations before enabling writes"

    # Low-level -------------------------------------------------------------------------
    def apply_sql_file(self, path: Path) -> None:
        for statement in split_statements(self.qualify(path.read_text())):
            self.execute(statement)

    def qualify(self, sql: str) -> str:
        """Point SQL written against the default `hydra` database at the configured one."""
        if self.db == "hydra":
            return sql
        sql = re.sub(r"\bDATABASE IF NOT EXISTS hydra\b", f"DATABASE IF NOT EXISTS {self.db}", sql)
        return re.sub(r"\bhydra\.", f"{self.db}.", sql)

    def execute(self, sql: str) -> str:
        response = self._client.post(self.url, content=sql)
        _raise_for_status(response)
        return response.text

    def ping(self) -> bool:
        return self.execute("SELECT 1").strip() == "1"

    def count_rows(self, table: str) -> int:
        _validate_table_name(table)
        result = self.execute(f"SELECT count() FROM {self._table(table)}")
        return int(result.strip())

    def table_counts(self, tables: Iterable[str] = STREAM_TABLES) -> dict[str, int]:
        return {table: self.count_rows(table) for table in tables}

    def select_json_each_row(
        self, sql: str, parameters: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        result = self.execute_with_params(
            f"{sql.rstrip().rstrip(';')} FORMAT JSONEachRow", parameters or {}
        )
        return [json.loads(line) for line in result.splitlines() if line.strip()]

    def execute_with_params(self, sql: str, parameters: dict[str, Any]) -> str:
        request_params = {"query": self.qualify(sql)}
        request_params.update({f"param_{key}": value for key, value in parameters.items()})
        response = self._client.post(self.url, params=request_params)
        _raise_for_status(response)
        return response.text

    def insert_rows(self, table: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        qualified = self._table(table)
        body = "\n".join(json.dumps(row, sort_keys=True) for row in rows)
        response = self._client.post(
            self.url,
            params={"query": f"INSERT INTO {qualified} FORMAT JSONEachRow"},
            content=body,
        )
        _raise_for_status(response)

    def _table(self, table: str) -> str:
        _validate_table_name(table)
        name = table.split(".", 1)[1] if table.startswith("hydra.") else table
        return f"{self.db}.{name}" if "." not in name else name

    # Writers ---------------------------------------------------------------------------
    def insert_executable_market_states(
        self,
        states: list[ExecutableMarketState],
        *,
        received_at: datetime | None = None,
        source: str = "rest",
    ) -> None:
        rows = [
            {
                "snapshot_id": state.snapshot_id or "",
                "market_id": state.market_id or "",
                "token_id": state.token_id,
                "observed_at": clickhouse_datetime64(state.observed_at),
                "received_at": clickhouse_datetime64(received_at or state.observed_at),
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
            for state in states
        ]
        self.insert_rows("executable_market_states", rows)

    def insert_book_snapshots(
        self,
        snapshots: list[OrderBookSnapshot],
        *,
        received_at: datetime | None = None,
        source: str = "rest",
    ) -> None:
        self.insert_rows(
            "book_snapshots",
            [
                book_snapshot_row(snapshot, received_at=received_at, source=source)
                for snapshot in snapshots
            ],
        )

    def insert_trades(self, trades: list[MarketTrade]) -> None:
        rows = [
            {
                "trade_id": trade.trade_id,
                "market_id": trade.condition_id or "",
                "token_id": trade.asset or "",
                "observed_at": clickhouse_datetime64(trade.observed_at)
                if trade.observed_at
                else None,
                "price": trade.price,
                "size": trade.size,
                "side": trade.side,
                "raw_event_id": trade.raw_event_id or "",
                "transaction_hash": trade.transaction_hash,
            }
            for trade in trades
        ]
        self.insert_rows("trades", rows)

    # Readers ---------------------------------------------------------------------------
    def fetch_executable_market_states(
        self,
        *,
        market_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self.select_json_each_row(
            """
            SELECT
              market_id, token_id, observed_at, best_bid, best_ask, spread,
              synthetic_midpoint, buy_fill_price, sell_fill_price, requested_size,
              display_price_risky
            FROM hydra.executable_market_states
            WHERE market_id = {market_id:String}
            ORDER BY observed_at ASC
            LIMIT {limit:UInt32}
            """,
            {"market_id": market_id, "limit": limit},
        )

    def book_as_of(self, token_id: str, at: datetime) -> OrderBookSnapshot | None:
        """The book Hydra had received for ``token_id`` at local time ``at``."""
        rows = self.select_json_each_row(
            f"""
            SELECT {_SNAPSHOT_COLUMNS}
            FROM hydra.book_snapshots
            WHERE token_id = {{token_id:String}} AND received_at <= {{at:DateTime64(3, 'UTC')}}
            ORDER BY received_at DESC
            LIMIT 1
            """,
            {"token_id": token_id, "at": clickhouse_datetime64(at)},
        )
        return snapshot_from_row(rows[0]) if rows else None

    def books_as_of(
        self, queries: list[tuple[str, str, datetime]]
    ) -> dict[str, OrderBookSnapshot | None]:
        """Batch as-of lookup with one ASOF JOIN. ``queries`` holds (key, token_id, at)."""
        if not queries:
            return {}
        values = ", ".join(_values_row(key, token_id, at) for key, token_id, at in queries)
        columns = ", ".join(f"s.{column}" for column in _SNAPSHOT_COLUMN_NAMES)
        rows = self.select_json_each_row(
            f"""
            SELECT q.query_key AS query_key, {columns}
            FROM (
              SELECT * FROM values(
                'query_key String, token_id String, at DateTime64(3, \\'UTC\\')', {values}
              )
            ) AS q
            ASOF LEFT JOIN hydra.book_snapshots AS s
              ON q.token_id = s.token_id AND q.at >= s.received_at
            SETTINGS join_use_nulls = 1
            """
        )
        result: dict[str, OrderBookSnapshot | None] = {key: None for key, _, _ in queries}
        for row in rows:
            key = row.pop("query_key")
            row = {name.removeprefix("s."): value for name, value in row.items()}
            result[key] = snapshot_from_row(row) if row.get("snapshot_id") else None
        return result

    def latest_books(self, token_ids: list[str]) -> dict[str, OrderBookSnapshot]:
        if not token_ids:
            return {}
        rows = self.select_json_each_row(
            f"""
            SELECT {_SNAPSHOT_COLUMNS}
            FROM hydra.book_snapshots
            WHERE token_id IN {{token_ids:Array(String)}}
            ORDER BY token_id, received_at DESC
            LIMIT 1 BY token_id
            """,
            {"token_ids": _array_param(token_ids)},
        )
        return {row["token_id"]: snapshot_from_row(row) for row in rows}

    def book_series(self, token_id: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        return self.select_json_each_row(
            """
            SELECT received_at, best_bid, best_ask, mid, spread
            FROM hydra.book_snapshots
            WHERE token_id = {token_id:String}
              AND received_at BETWEEN {start:DateTime64(3, 'UTC')} AND {end:DateTime64(3, 'UTC')}
            ORDER BY received_at
            """,
            {
                "token_id": token_id,
                "start": clickhouse_datetime64(start),
                "end": clickhouse_datetime64(end),
            },
        )

    def stream_coverage(self) -> dict[str, Any]:
        rows = self.select_json_each_row(
            """
            SELECT
              min(received_at) AS first_received_at,
              max(received_at) AS last_received_at,
              uniqExact(token_id) AS tokens
            FROM hydra.book_snapshots
            """
        )
        return rows[0] if rows else {}


_SNAPSHOT_COLUMN_NAMES = (
    "snapshot_id",
    "market_id",
    "token_id",
    "exchange_ts",
    "received_at",
    "source",
    "bid_prices",
    "bid_sizes",
    "ask_prices",
    "ask_sizes",
    "tick_size",
    "book_hash",
)
_SNAPSHOT_COLUMNS = ", ".join(_SNAPSHOT_COLUMN_NAMES)


def book_snapshot_row(
    snapshot: OrderBookSnapshot,
    *,
    received_at: datetime | None = None,
    source: str = "rest",
) -> dict[str, Any]:
    bids = sorted(snapshot.bids, key=lambda level: level.price, reverse=True)[:MAX_LEVELS_PER_SIDE]
    asks = sorted(snapshot.asks, key=lambda level: level.price)[:MAX_LEVELS_PER_SIDE]
    best_bid = bids[0].price if bids else None
    best_ask = asks[0].price if asks else None
    both = best_bid is not None and best_ask is not None
    return {
        "snapshot_id": snapshot.snapshot_id or "",
        "market_id": snapshot.market_id or "",
        "token_id": snapshot.token_id,
        "exchange_ts": clickhouse_datetime64(snapshot.observed_at),
        "received_at": clickhouse_datetime64(received_at or snapshot.observed_at),
        "source": source,
        "bid_prices": [level.price for level in bids],
        "bid_sizes": [level.size for level in bids],
        "ask_prices": [level.price for level in asks],
        "ask_sizes": [level.size for level in asks],
        "best_bid": best_bid,
        "best_ask": best_ask,
        "mid": (best_bid + best_ask) / 2 if both else None,
        "spread": best_ask - best_bid if both else None,
        "tick_size": snapshot.tick_size,
        "book_hash": snapshot.book_hash or "",
    }


def snapshot_from_row(row: dict[str, Any]) -> OrderBookSnapshot:
    return OrderBookSnapshot(
        snapshot_id=row.get("snapshot_id") or None,
        market_id=row.get("market_id") or None,
        token_id=row["token_id"],
        observed_at=parse_clickhouse_datetime(row.get("received_at") or row["exchange_ts"]),
        bids=[
            BookLevel(price=price, size=size)
            for price, size in zip(
                row.get("bid_prices") or [], row.get("bid_sizes") or [], strict=False
            )
        ],
        asks=[
            BookLevel(price=price, size=size)
            for price, size in zip(
                row.get("ask_prices") or [], row.get("ask_sizes") or [], strict=False
            )
        ],
        tick_size=row.get("tick_size"),
        book_hash=row.get("book_hash") or None,
    )


def split_statements(sql: str) -> list[str]:
    """Split a migration file on ';', dropping full-line '--' comments."""
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [statement.strip() for statement in "\n".join(lines).split(";") if statement.strip()]


def clickhouse_datetime64(value: datetime) -> str:
    if value.tzinfo is not None:
        value = value.astimezone(UTC)
    return value.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


# Backwards-compatible alias used by older callers/tests.
_clickhouse_datetime64 = clickhouse_datetime64


def parse_clickhouse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def _values_row(key: str, token_id: str, at: datetime) -> str:
    at_literal = _sql_string(clickhouse_datetime64(at))
    return f"({_sql_string(key)}, {_sql_string(token_id)}, toDateTime64({at_literal}, 3, 'UTC'))"


def _sql_string(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _array_param(values: list[str]) -> str:
    return "[" + ",".join(_sql_string(value) for value in values) + "]"


def _validate_identifier(name: str) -> None:
    if not name or not name.replace("_", "").isalnum():
        raise ValueError(f"invalid ClickHouse identifier: {name}")


def _validate_table_name(table: str) -> None:
    parts = table.split(".")
    if not parts or any(not part.replace("_", "").isalnum() for part in parts):
        raise ValueError(f"invalid ClickHouse table name: {table}")


def _raise_for_status(response: httpx.Response) -> None:
    if response.is_error:
        raise httpx.HTTPStatusError(
            f"ClickHouse error {response.status_code}: {response.text[:500]}",
            request=response.request,
            response=response,
        )
