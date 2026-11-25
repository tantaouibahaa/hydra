from datetime import UTC, datetime

from hydra_contracts.parser import parse_market_rules
from hydra_schemas.books import ExecutableMarketState
from hydra_schemas.discrepancies import Discrepancy
from hydra_schemas.events import RawEventEnvelope, StoredPayload
from hydra_schemas.execution import FillAttribution, OrderIntent, SimulatedFill
from hydra_schemas.links import MarketSourceLink
from hydra_schemas.markets import CanonicalMarket
from hydra_schemas.signals import MarketSignal
from hydra_schemas.sources import SourceEvent
from hydra_storage.migrations import apply_postgres_migrations
from hydra_storage.records import SPECS

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def test_migrations_apply_once(pg_store) -> None:
    assert apply_postgres_migrations(pg_store) == []
    tables = {
        row["table_name"]
        for row in pg_store.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    assert set(SPECS) <= tables


def test_postgres_round_trips_every_pipeline_record(pg_store) -> None:
    envelope = RawEventEnvelope.from_stored_payload(
        source="polymarket.gamma.markets",
        source_type="market_metadata",
        stored_payload=StoredPayload(
            object_path="local://x/y.json", payload_hash="h", byte_count=1
        ),
    )
    market = CanonicalMarket(
        market_id="m1",
        raw_event_id=envelope.event_id,
        question="Will the SEC approve the filing?",
        rules_text="Resolves per https://www.sec.gov/ press release.",
        token_ids=["t-yes", "t-no"],
    )
    state = ExecutableMarketState(
        snapshot_id="snap-1", market_id="m1", token_id="t-yes", observed_at=NOW, requested_size=10
    )
    source = SourceEvent(source_event_id="src-1", source="sec", source_type="rss", text="x")
    link = MarketSourceLink(source_event_id="src-1", market_id="m1", score=0.5)
    signal = MarketSignal(signal_id="sig-1", strategy="source_reaction", market_id="m1")
    intent = OrderIntent(
        intent_id="int-1", market_id="m1", token_id="t-yes", side="buy", price=0.5, size=10
    )
    fill = SimulatedFill(
        fill_id="fill-1",
        intent_id="int-1",
        market_id="m1",
        token_id="t-yes",
        side="buy",
        status="filled",
        requested_price=0.5,
        requested_size=10,
        fill_price=0.5,
        filled_size=10,
    )
    attribution = FillAttribution(
        fill_id="fill-1",
        intent_id="int-1",
        market_id="m1",
        token_id="t-yes",
        side="buy",
        status="filled",
        basis="test",
    )
    discrepancy = Discrepancy(
        discrepancy_id="d1", kind="neg_risk_yes_basket", gross_edge=0.02, net_edge=0.01
    )

    pg_store.save_raw_event(envelope)
    pg_store.save_canonical_market(market)
    pg_store.save_parsed_rule(parse_market_rules(market))
    pg_store.save_executable_market_state(state)
    pg_store.save_source_event(source)
    pg_store.save_market_source_link(link)
    pg_store.save_signal(signal)
    pg_store.save_order_intent(intent)
    pg_store.save_simulated_fill(fill)
    pg_store.save_fill_attribution(attribution)
    pg_store.save_discrepancy(discrepancy)
    # Upserts are idempotent.
    pg_store.save_signal(signal)
    pg_store.save_canonical_market(market)

    assert [m.market_id for m in pg_store.list_canonical_markets()] == ["m1"]
    assert pg_store.list_canonical_markets()[0].token_ids == ["t-yes", "t-no"]
    assert pg_store.list_parsed_rules()[0].primary_source.startswith("https://www.sec.gov")
    assert pg_store.list_executable_market_states()[0].snapshot_id == "snap-1"
    assert len(pg_store.list_signals()) == 1
    assert pg_store.list_order_intents()[0].intent_id == "int-1"
    assert pg_store.list_simulated_fills()[0].fill_price == 0.5
    assert pg_store.list_fill_attributions()[0].basis == "test"
    assert pg_store.list_discrepancies()[0].kind == "neg_risk_yes_basket"
    assert pg_store.get_record("market_source_links", "src-1:m1") is not None
    counts = pg_store.count_records()
    assert counts["raw_events"] == 1
    assert counts["signals"] == 1
