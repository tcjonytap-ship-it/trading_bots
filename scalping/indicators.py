from __future__ import annotations
from btc.models import Candle


def ema(values: list[float], period: int) -> list[float | None]:
    if len(values) < period:
        return [None] * len(values)
    k = 2.0 / (period + 1)
    result: list[float | None] = [None] * (period - 1)
    seed = sum(values[:period]) / period
    result.append(seed)
    for v in values[period:]:
        result.append(result[-1] * (1 - k) + v * k)
    return result


def atr(candles: list[Candle], period: int) -> list[float | None]:
    if len(candles) < period + 1:
        return [None] * len(candles)
    trs: list[float] = []
    for i in range(1, len(candles)):
        c = candles[i]
        prev_close = candles[i - 1].close
        tr = max(
            c.high - c.low,
            abs(c.high - prev_close),
            abs(c.low - prev_close),
        )
        trs.append(tr)
    # First candle has no TR, so result[0] is None
    result: list[float | None] = [None] * period
    seed = sum(trs[:period]) / period
    result.append(seed)
    for tr in trs[period:]:
        result.append((result[-1] * (period - 1) + tr) / period)
    return result


def rsi(values: list[float], period: int) -> list[float | None]:
    if len(values) < period + 1:
        return [None] * len(values)
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(values)):
        delta = values[i] - values[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    result: list[float | None] = [None] * period
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    def _rsi_val(ag: float, al: float) -> float:
        if al == 0.0:
            return 100.0
        return 100.0 - 100.0 / (1.0 + ag / al)

    result.append(_rsi_val(avg_gain, avg_loss))
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        result.append(_rsi_val(avg_gain, avg_loss))
    return result


def supertrend(
    candles: list[Candle],
    period: int,
    multiplier: float,
) -> list[dict | None]:
    """
    SuperTrend indicator matching the standard Pine Script / TradingView algorithm.

    Returns a list aligned to candles:
        {"trend": "BULLISH"|"BEARISH", "value": float, "flipped": bool}
    None for warmup bars.
    """
    atr_values = atr(candles, period)
    result: list[dict | None] = [None] * len(candles)

    prev_upper: float | None = None
    prev_lower: float | None = None
    prev_trend: str | None = None

    for i, c in enumerate(candles):
        if atr_values[i] is None:
            continue

        hl2 = (c.high + c.low) / 2.0
        raw_upper = hl2 + multiplier * atr_values[i]
        raw_lower = hl2 - multiplier * atr_values[i]

        if prev_upper is None:
            # Seed first valid bar — no prev candle to apply band-locking
            final_upper = raw_upper
            final_lower = raw_lower
            trend = "BULLISH" if c.close > final_lower else "BEARISH"
            result[i] = {
                "trend": trend,
                "value": final_lower if trend == "BULLISH" else final_upper,
                "flipped": False,
            }
            prev_upper = final_upper
            prev_lower = final_lower
            prev_trend = trend
            continue

        prev_close = candles[i - 1].close

        # Band-locking: lower band can only move up when price was above it
        final_lower = max(raw_lower, prev_lower) if prev_close > prev_lower else raw_lower
        # Band-locking: upper band can only move down when price was below it
        final_upper = min(raw_upper, prev_upper) if prev_close < prev_upper else raw_upper

        if prev_trend == "BULLISH":
            trend = "BULLISH" if c.close > final_lower else "BEARISH"
        else:
            trend = "BEARISH" if c.close < final_upper else "BULLISH"

        flipped = trend != prev_trend
        result[i] = {
            "trend": trend,
            "value": final_lower if trend == "BULLISH" else final_upper,
            "flipped": flipped,
        }
        prev_upper = final_upper
        prev_lower = final_lower
        prev_trend = trend

    return result
