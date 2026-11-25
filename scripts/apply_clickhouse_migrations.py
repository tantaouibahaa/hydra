import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from hydra_storage.factory import open_clickhouse  # noqa: E402
from hydra_storage.migrations import apply_clickhouse_migrations  # noqa: E402


def main() -> None:
    applied = apply_clickhouse_migrations(open_clickhouse())
    print(f"applied {applied}" if applied else "clickhouse schema up to date")


if __name__ == "__main__":
    main()
