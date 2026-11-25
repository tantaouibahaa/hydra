from collections.abc import Iterable


def size_adjusted_fill_price(
    levels: Iterable[tuple[float, float]], target_size: float
) -> float | None:
    if target_size <= 0:
        raise ValueError("target_size must be positive")

    remaining = target_size
    notional = 0.0
    filled = 0.0
    for price, size in levels:
        take = min(size, remaining)
        notional += price * take
        filled += take
        remaining -= take
        if remaining <= 0:
            break

    if filled < target_size:
        return None
    return notional / filled
