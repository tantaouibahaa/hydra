#!/usr/bin/env bash
set -euo pipefail

python -m compileall packages apps services scripts
pytest
docker compose config >/dev/null
PYTHONPATH=packages:. python scripts/collect_once.py --fixture tests/fixtures/polymarket/sample_market.json --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_book.py --fixture tests/fixtures/polymarket/sample_book.json --requested-size 50 --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_source.py --source example-regulator --fixture tests/fixtures/sources/regulator_release.html --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/link_source_market.py --source-fixture tests/fixtures/sources/regulator_release.html --market-fixture tests/fixtures/polymarket/sample_market.json --source example-regulator >/dev/null
PYTHONPATH=packages:. python scripts/paper_decision.py --source-fixture tests/fixtures/sources/regulator_release.html --market-fixture tests/fixtures/polymarket/sample_market.json --book-fixture tests/fixtures/polymarket/sample_book.json --source example-regulator --side buy --price 0.58 --size 10 >/dev/null
