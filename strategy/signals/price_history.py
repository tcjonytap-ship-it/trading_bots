from __future__ import annotations
import math
from dataclasses import dataclass


@dataclass
class PriceCandle:
    timestamp: int
    price: float


@dataclass
class HistorySignal:
    vwap_short: float       # avg price over last SHORT_WINDOW candles
    vwap_long: float        # avg price over all candles
    momentum: float         # (vwap_short - vwap_long): positive = price rising
    volatility: float       # std dev of prices in recent window
    candle_count: int
    confidence: float       # 0..1 based on how many candles we have


SHORT_WINDOW = 12           # ~1h at 5-min candles; candles must be oldest-first (CLOB API order)
MIN_CANDLES  = 6            # minimum to produce a signal
FULL_CANDLES = 72           # target candle count for max confidence (6h × 12/hr)


def price_history_signal(candles: list[PriceCandle]) -> HistorySignal | None:
    if len(candles) < MIN_CANDLES:
        return None

    prices = [c.price for c in candles]
    recent = prices[-SHORT_WINDOW:]

    vwap_short = sum(recent) / len(recent)
    vwap_long = sum(prices) / len(prices)
    momentum = vwap_short - vwap_long

    variance = sum((p - vwap_short) ** 2 for p in recent) / len(recent)
    volatility = math.sqrt(variance)

    confidence = min(len(candles), FULL_CANDLES) / FULL_CANDLES

    return HistorySignal(
        vwap_short=vwap_short,
        vwap_long=vwap_long,
        momentum=momentum,
        volatility=volatility,
        candle_count=len(candles),
        confidence=confidence,
    )


def momentum_adjusted_price(base_price: float, signal: HistorySignal) -> float:
    """
    Nudge base_price in the direction of recent momentum.
    The adjustment is proportional to variance (p*(1-p)) so it naturally
    shrinks near extremes and is strongest near 0.5.
    """
    variance_weight = base_price * (1.0 - base_price)
    MOMENTUM_SCALE = 3.0   # tunable: how strongly to follow momentum
    adjustment = MOMENTUM_SCALE * signal.momentum * variance_weight
    return max(0.001, min(0.999, base_price + adjustment))
