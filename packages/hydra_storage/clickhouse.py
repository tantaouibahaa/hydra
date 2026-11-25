import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.trades import MarketTrade


@dataclass(frozen=True)
class ClickHouseConfig:
    url: str


class ClickHouseStore:
    def __init__(self, config: ClickHouseConfig) -> None:
        self.config = config
        self.url = config.url.rstrip("/")

    def connect_message(self) -> str:
        return "clickhouse adapter ready; apply migrations before enabling writes"

    def apply_sql_file(self, path: Path) -> None:
        for statement in split_statements(path.read_text()):
            self.execute(statement)

    def execute(self, sql: str) -> str:
        response = httpx.post(self.url, content=sql, timeout=30)
        response.raise_for_status()
        return response.text

    def ping(self) -> bool:
        return self.execute("SELECT 1").strip() == "1"

    def count_rows(self, table: str) -> int:
        _validate_table_name(table)
        result = self.execute(f"SELECT count() FROM {table}")
        return int(result.strip())

    def insert_executable_market_states(self, states: list[ExecutableMarketState]) -> None:
        if not states:
            return
        rows = [
            {
                "market_id": state.market_id or "",
                "token_id": state.token_id,
                "observed_at": _clickhouse_datetime64(state.observed_at),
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
        self._insert_json_each_row("hydra.executable_market_states", rows)

    def insert_trades(self, trades: list[MarketTrade]) -> None:
        if not trades:
            return
        rows = [
            {
                "trade_id": trade.trade_id,
                "market_id": trade.condition_id or "",
                "token_id": trade.asset or "",
                "observed_at": _clickhouse_datetime64(trade.observed_at)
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
        self._insert_json_each_row("hydra.trades", rows)

    def fetch_executable_market_states(
        self,
        *,
        market_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self.select_json_each_row(
            """
            SELECT
              market_id,
              token_id,
              observed_at,
              best_bid,
              best_ask,
              spread,
              synthetic_midpoint,
              buy_fill_price,
              sell_fill_price,
              requested_size,
              display_price_risky
            FROM hydra.executable_market_states
            WHERE market_id = {market_id:String}
            ORDER BY observed_at ASC
            LIMIT {limit:UInt32}
            """,
            {"market_id": market_id, "limit": limit},
        )

    def select_json_each_row(
        self, sql: str, parameters: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        result = self.execute_with_params(f"{sql.rstrip(';')} FORMAT JSONEachRow", parameters or {})
        return [json.loads(line) for line in result.splitlines() if line.strip()]

    def execute_with_params(self, sql: str, parameters: dict[str, Any]) -> str:
        request_params = {"query": sql}
        request_params.update({f"param_{key}": value for key, value in parameters.items()})
        response = httpx.post(self.url, params=request_params, timeout=30)
        response.raise_for_status()
        return response.text

    def _insert_json_each_row(self, table: str, rows: list[dict[str, Any]]) -> None:
        _validate_table_name(table)
        body = "\n".join(json.dumps(row, sort_keys=True) for row in rows)
        response = httpx.post(
            self.url,
            params={"query": f"INSERT INTO {table} FORMAT JSONEachRow"},
            content=body,
            timeout=30,
        )
        response.raise_for_status()


def split_statements(sql: str) -> list[str]:
    """Split a migration file on ';', dropping full-line '--' comments."""
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [statement.strip() for statement in "\n".join(lines).split(";") if statement.strip()]


def _clickhouse_datetime64(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _validate_table_name(table: str) -> None:
    parts = table.split(".")
    if not parts or any(not part.replace("_", "").isalnum() for part in parts):
        raise ValueError(f"invalid ClickHouse table name: {table}")
