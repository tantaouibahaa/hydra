import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from hydra_core.config import get_settings  # noqa: E402
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book  # noqa: E402
from hydra_polymarket.data_api import normalize_trade  # noqa: E402
from hydra_storage.clickhouse import ClickHouseConfig, ClickHouseStore  # noqa: E402
from hydra_storage.migrations import apply_clickhouse_migrations  # noqa: E402


def main() -> None:
    settings = get_settings()
    store = ClickHouseStore(ClickHouseConfig(settings.clickhouse_url))
    apply_clickhouse_migrations(store)

    book_payload = json.loads((ROOT / "tests/fixtures/polymarket/sample_book.json").read_text())
    trade_payload = json.loads((ROOT / "tests/fixtures/polymarket/sample_trade.json").read_text())
    state = compute_executable_market_state(normalize_clob_book(book_payload), requested_size=50)
    trade = normalize_trade(trade_payload)

    before_states = store.count_rows("hydra.executable_market_states")
    before_trades = store.count_rows("hydra.trades")
    store.insert_executable_market_states([state])
    store.insert_trades([trade])
    after_states = store.count_rows("hydra.executable_market_states")
    after_trades = store.count_rows("hydra.trades")
    fetched_states = store.fetch_executable_market_states(market_id=state.market_id or "", limit=5)

    print(
        json.dumps(
            {
                "ping": store.ping(),
                "executable_market_states_before": before_states,
                "executable_market_states_after": after_states,
                "trades_before": before_trades,
                "trades_after": after_trades,
                "fetched_state_count": len(fetched_states),
                "latest_state": fetched_states[-1] if fetched_states else None,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
