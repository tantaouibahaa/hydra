from hydra_execution.intents import create_paper_order_intent
from hydra_schemas.signals import MarketSignal


def test_create_paper_order_intent_requires_explicit_trade_terms() -> None:
    signal = MarketSignal(
        signal_id="signal-1",
        strategy="source_reaction",
        market_id="market-1",
        source_event_ids=["source-1"],
    )

    intent = create_paper_order_intent(
        signal=signal,
        token_id="token-1",
        side="buy",
        price=0.58,
        size=10,
    )

    assert intent.mode == "paper"
    assert intent.side == "buy"
    assert intent.evidence_ids == ["signal-1", "source-1"]
