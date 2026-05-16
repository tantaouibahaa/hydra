def polymarket_fee_estimate(price: float, size: float, fee_rate_bps: float) -> float:
    if not 0 <= price <= 1:
        raise ValueError("price must be between 0 and 1")
    if size < 0:
        raise ValueError("size must be non-negative")
    fee_rate = fee_rate_bps / 10_000
    return size * fee_rate * price * (1 - price)

