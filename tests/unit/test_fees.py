import pytest

from hydra_risk.fees import fee_rate_from_payload, polymarket_fee_estimate, taker_fee


def test_fee_table_matches_published_values() -> None:
    # Polymarket fee table, 100 shares: 0.05 rate -> $1.25 at 50c, $0.45 at 10c.
    assert taker_fee(0.50, 100, 0.05) == 1.25
    assert taker_fee(0.10, 100, 0.05) == 0.45
    assert taker_fee(0.30, 100, 0.01) == 0.21
    assert taker_fee(0.30, 100, 0.05) == taker_fee(0.70, 100, 0.05)


def test_fee_rounds_to_five_decimals_and_legacy_bps_helper() -> None:
    assert taker_fee(0.999, 1, 0.01) == 0.00001
    assert taker_fee(0.9999, 1, 0.01) == 0.0
    assert polymarket_fee_estimate(0.5, 100, 500) == 1.25


def test_fee_rate_from_gamma_payload() -> None:
    schedule = {"exponent": 1, "rate": 0.01, "takerOnly": True}
    assert fee_rate_from_payload({"feesEnabled": True, "feeSchedule": schedule}) == 0.01
    assert fee_rate_from_payload({"feesEnabled": False, "feeSchedule": None}) == 0.0
    assert fee_rate_from_payload({}) == 0.05


def test_invalid_fee_inputs() -> None:
    with pytest.raises(ValueError):
        taker_fee(1.5, 1, 0.05)
