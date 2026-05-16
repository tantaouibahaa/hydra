#!/usr/bin/env bash
set -euo pipefail

python -m compileall packages apps services scripts
pytest
docker compose config >/dev/null
PYTHONPATH=packages:. python scripts/collect_once.py --fixture tests/fixtures/polymarket/sample_market.json --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_book.py --fixture tests/fixtures/polymarket/sample_book.json --requested-size 50 --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_source.py --source example-regulator --fixture tests/fixtures/sources/regulator_release.html --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_trades.py --fixture tests/fixtures/polymarket/sample_trade.json --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_holders.py --fixture tests/fixtures/polymarket/sample_holders.json --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/list_domain_sources.py --domain policy_regulatory_business >/dev/null
PYTHONPATH=packages:. python scripts/collect_domain_markets.py --domain policy_regulatory_business --fixture tests/fixtures/polymarket/domain_markets.json --metadata-backend none >/dev/null
PYTHONPATH=packages:. python scripts/collect_domain_sources.py --domain policy_regulatory_business --source sec_press_releases --fixture tests/fixtures/sources/regulator_release.html --metadata-backend none --no-write-raw >/dev/null
HYDRA_DATA_DIR=.hydra-data/dev-bootstrap-domain PYTHONPATH=packages:. python scripts/collect_domain_markets.py --domain policy_regulatory_business --fixture tests/fixtures/polymarket/domain_markets.json --metadata-backend local --no-write-raw >/dev/null
HYDRA_DATA_DIR=.hydra-data/dev-bootstrap-domain PYTHONPATH=packages:. python scripts/collect_domain_sources.py --domain policy_regulatory_business --source sec_press_releases --fixture tests/fixtures/sources/regulator_release.html --metadata-backend local --no-write-raw >/dev/null
HYDRA_DATA_DIR=.hydra-data/dev-bootstrap-domain PYTHONPATH=packages:. python scripts/link_domain_sources.py --domain policy_regulatory_business --market-id policy-market-1 >/dev/null
HYDRA_DATA_DIR=.hydra-data/dev-bootstrap-domain PYTHONPATH=packages:. python scripts/domain_replay_summary.py --domain policy_regulatory_business --market-id policy-market-1 >/dev/null
PYTHONPATH=packages:. python scripts/link_source_market.py --source-fixture tests/fixtures/sources/regulator_release.html --market-fixture tests/fixtures/polymarket/sample_market.json --source example-regulator >/dev/null
PYTHONPATH=packages:. python scripts/paper_decision.py --source-fixture tests/fixtures/sources/regulator_release.html --market-fixture tests/fixtures/polymarket/sample_market.json --book-fixture tests/fixtures/polymarket/sample_book.json --source example-regulator --side buy --price 0.58 --size 10 >/dev/null
PYTHONPATH=packages:. python scripts/replay_window.py --source-fixture tests/fixtures/sources/regulator_release.html --market-fixture tests/fixtures/polymarket/sample_market.json --book-fixture tests/fixtures/polymarket/sample_book.json --source example-regulator >/dev/null
PYTHONPATH=packages:. python scripts/scan_discrepancy.py --yes-book-fixture tests/fixtures/polymarket/sample_yes_book.json --no-book-fixture tests/fixtures/polymarket/sample_no_book.json --market-id sample-market-1 --size 10 >/dev/null
PYTHONPATH=packages:. python scripts/simulate_paper_fill.py --entry-book-fixture tests/fixtures/polymarket/sample_book.json --mark-book-fixture tests/fixtures/polymarket/sample_book.json --market-id sample-market-1 --token-id 123 --side buy --price 0.60 --size 50 >/dev/null
PYTHONPATH=packages:. python scripts/performance_report.py --metadata-dir tests/fixtures >/dev/null
