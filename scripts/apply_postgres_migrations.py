import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from hydra_core.config import get_settings  # noqa: E402
from hydra_storage.migrations import apply_postgres_migrations  # noqa: E402
from hydra_storage.postgres import PostgresConfig, PostgresStore  # noqa: E402


def main() -> None:
    store = PostgresStore(PostgresConfig(get_settings().postgres_dsn))
    applied = apply_postgres_migrations(store)
    print(f"applied {applied}" if applied else "postgres schema up to date")


if __name__ == "__main__":
    main()
