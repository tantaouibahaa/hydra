from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT))

from services.collectors.domain_source_events import main  # noqa: E402


if __name__ == "__main__":
    main()
