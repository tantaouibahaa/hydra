import json
from pathlib import Path

from hydra_execution.intents import create_paper_order_intent
from hydra_polymarket.clob import compute_executable_market_state, normalize_clob_book
from hydra_replay.attribution import attribute_fill_to_mark
from hydra_replay.simulator import simulate_order_intent
from hydra_schemas.signals import MarketSignal


def test_simulate_buy_paper_intent_and_attribute_to_mark() -> None:
    signal = MarketSignal(signal_id="signal-1", strategy="manual", market_id="sample-market-1")
    intent = create_paper_order_intent(
        signal=signal,
        token_id="123",
        side="buy",
        price=0.60,
        size=50,
    )
    entry_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_book.json").read_text())
        ),
        requested_size=50,
    )

    fill = simulate_order_intent(intent=intent, market_state=entry_state)
    attribution = attribute_fill_to_mark(fill=fill, mark_state=entry_state)

    assert fill.status == "filled"
    assert fill.fill_price == 0.588
    assert attribution.basis == "exit_at_size_adjusted_bid"
    assert attribution.mark_price == 0.44
    assert round(attribution.mark_to_market_pnl or 0, 2) == -7.4


def test_simulate_buy_rejects_when_limit_is_too_low() -> None:
    signal = MarketSignal(signal_id="signal-1", strategy="manual", market_id="sample-market-1")
    intent = create_paper_order_intent(
        signal=signal,
        token_id="123",
        side="buy",
        price=0.57,
        size=50,
    )
    entry_state = compute_executable_market_state(
        normalize_clob_book(
            json.loads(Path("tests/fixtures/polymarket/sample_book.json").read_text())
        ),
        requested_size=50,
    )

    fill = simulate_order_intent(intent=intent, market_state=entry_state)

    assert fill.status == "rejected"
    assert fill.fill_price is None
    assert "exceeds limit" in (fill.reason or "")
