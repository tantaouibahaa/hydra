from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from hydra_core.config import get_settings  # noqa: E402
from hydra_storage.clickhouse import ClickHouseConfig, ClickHouseStore  # noqa: E402


def main() -> None:
    settings = get_settings()
    store = ClickHouseStore(ClickHouseConfig(settings.clickhouse_url))
    for migration in sorted((ROOT / "migrations/clickhouse").glob("*.sql")):
        store.apply_sql_file(migration)
        print(f"applied {migration}")


if __name__ == "__main__":
    main()
