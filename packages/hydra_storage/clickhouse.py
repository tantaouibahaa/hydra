from dataclasses import dataclass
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
        for statement in _split_statements(path.read_text()):
            self.execute(statement)

    def execute(self, sql: str) -> str:
        response = httpx.post(self.url, content=sql, timeout=30)
        response.raise_for_status()
        return response.text

    def insert_executable_market_states(self, states: list[ExecutableMarketState]) -> None:
        if not states:
            return
        rows = [
            {
                "market_id": state.market_id or "",
                "token_id": state.token_id,
                "observed_at": state.observed_at.isoformat(),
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
                "observed_at": trade.observed_at.isoformat() if trade.observed_at else None,
                "price": trade.price,
                "size": trade.size,
                "side": trade.side,
                "raw_event_id": trade.raw_event_id or "",
                "transaction_hash": trade.transaction_hash,
            }
            for trade in trades
        ]
        self._insert_json_each_row("hydra.trades", rows)

    def _insert_json_each_row(self, table: str, rows: list[dict[str, Any]]) -> None:
        import json

        body = "\n".join(json.dumps(row, sort_keys=True) for row in rows)
        response = httpx.post(
            f"{self.url}/?query=INSERT%20INTO%20{table}%20FORMAT%20JSONEachRow",
            content=body,
            timeout=30,
        )
        response.raise_for_status()


def _split_statements(sql: str) -> list[str]:
    return [statement.strip() for statement in sql.split(";") if statement.strip()]
