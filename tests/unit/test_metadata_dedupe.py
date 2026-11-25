import json
from pathlib import Path

from hydra_polymarket.gamma import normalize_gamma_market
from hydra_schemas.signals import MarketSignal
from hydra_storage.factory import open_metadata_store
from hydra_storage.local_metadata import LocalMetadataStore
from hydra_storage.records import SPECS


def test_rerunning_a_stage_does_not_duplicate_jsonl_rows(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    signal = MarketSignal(signal_id="s1", strategy="source_reaction", market_id="m1")

    assert store.save_signal(signal) is True
    assert store.save_signal(signal) is False
    # A fresh store instance (a new process) must also see the existing row.
    assert LocalMetadataStore(tmp_path).save_signal(signal) is False

    assert len(store.read_jsonl("signals.jsonl")) == 1
    assert len(store.list_signals()) == 1


def test_immutable_records_keep_their_first_version(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    store.save_signal(MarketSignal(signal_id="s1", strategy="a", market_id="m1", confidence=0.1))
    store.save_signal(MarketSignal(signal_id="s1", strategy="a", market_id="m1", confidence=0.9))

    assert [signal.confidence for signal in store.list_signals()] == [0.1]
    assert len(store.read_jsonl("signals.jsonl")) == 1


def test_mutable_record_update_appends_and_latest_wins(tmp_path) -> None:
    from hydra_schemas.execution import FillAttribution

    store = LocalMetadataStore(tmp_path)
    base = dict(fill_id="f", intent_id="i", market_id="m", token_id="t", side="buy")
    store.save_fill_attribution(FillAttribution(**base, status="filled", basis="unmarked"))
    store.save_fill_attribution(FillAttribution(**base, status="filled", basis="marked"))

    attributions = store.list_fill_attributions()

    assert len(attributions) == 1
    assert attributions[0].basis == "marked"


def test_market_dedupes_on_market_id(tmp_path) -> None:
    store = LocalMetadataStore(tmp_path)
    payload = json.loads(Path("tests/fixtures/polymarket/sample_market.json").read_text())
    market = normalize_gamma_market(payload)

    store.save_canonical_market(market)
    store.save_canonical_market(market)

    assert len(store.list_canonical_markets()) == 1


def test_none_backend_discards_writes() -> None:
    store = open_metadata_store("none")

    assert store.save_signal(MarketSignal(signal_id="s", strategy="x", market_id="m")) is False
    assert store.list_signals() == []


def test_every_record_type_has_a_postgres_table() -> None:
    sql = "\n".join(path.read_text() for path in sorted(Path("migrations/postgres").glob("*.sql")))
    for name in SPECS:
        assert f"CREATE TABLE IF NOT EXISTS {name} (" in sql, name
