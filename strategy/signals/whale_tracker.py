from __future__ import annotations

# Total whale USD in a market that earns full confidence in the signal.
# Below this the signal is linearly discounted.
_MAX_USD_FULL_CONFIDENCE = 5_000.0


def whale_signal(
    condition_id: str,
    yes_token_id: str,
    no_token_id: str,
    whale_data: dict[str, dict[str, float]],
) -> tuple[float, float]:
    """
    Derive a probability estimate from aggregated whale positions.

    Returns:
      (signal, confidence)
      signal     — estimated YES probability based on whale money flow (0..1)
      confidence — 0..1, scales with total USD whales have at stake in this market

    When no whales hold a position in this market, returns (0.5, 0.0), which
    contributes zero weight to the confidence-weighted blend in probability.py.
    """
    positions = whale_data.get(condition_id)
    if not positions:
        return 0.5, 0.0

    yes_usd = positions.get(yes_token_id, 0.0)
    no_usd = positions.get(no_token_id, 0.0)
    total_usd = yes_usd + no_usd

    if total_usd == 0.0:
        return 0.5, 0.0

    signal = yes_usd / total_usd
    confidence = min(total_usd, _MAX_USD_FULL_CONFIDENCE) / _MAX_USD_FULL_CONFIDENCE

    return signal, confidence
