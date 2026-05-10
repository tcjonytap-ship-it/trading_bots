from __future__ import annotations
import math

# Platt scaling parameters derived from Polymarket calibration studies.
# α < 1 compresses probabilities toward 0.5 (markets overconfident at extremes).
# β ≈ 0 means no systematic directional bias.
# These are reasonable defaults; can be refined by running calibration on resolved trades.
PLATT_ALPHA = 0.85
PLATT_BETA  = 0.0

_CLIP = 1e-6   # avoid log(0)


def logit(p: float) -> float:
    p = max(_CLIP, min(1.0 - _CLIP, p))
    return math.log(p / (1.0 - p))


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def calibrate(raw_prob: float) -> float:
    """
    Apply Platt scaling: sigmoid(α·logit(p) + β).
    α < 1 → compress toward 0.5 (correct for overconfidence at extremes).
    α > 1 → stretch away from 0.5.
    """
    return sigmoid(PLATT_ALPHA * logit(raw_prob) + PLATT_BETA)


def spread_shrinkage(prob: float, spread: float, spread_scale: float = 0.10) -> float:
    """
    Shrink toward 0.5 when the bid-ask spread is wide.
    A spread of spread_scale (default 10 cents) → 50% shrinkage.
    """
    shrink_factor = spread / (spread + spread_scale)
    return prob * (1.0 - shrink_factor) + 0.5 * shrink_factor
