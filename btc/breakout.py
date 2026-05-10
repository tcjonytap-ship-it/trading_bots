from __future__ import annotations
from btc.config import btc_config
from btc.models import Candle, BreakoutSignal


def detect_consolidation(candles: list[Candle]) -> tuple[float, float, bool]:
    # Exclude the current (last) candle — it's the potential breakout candle
    lookback = candles[-(btc_config.RANGE_LOOKBACK + 1):-1]
    range_high = max(c.high for c in lookback)
    range_low = min(c.low for c in lookback)
    range_pct = (range_high - range_low) / range_low
    return range_high, range_low, range_pct < btc_config.MAX_RANGE_PCT


def confirm_volume(candles: list[Candle]) -> bool:
    baseline_candles = candles[-(btc_config.RANGE_LOOKBACK + 1):-1]
    if not baseline_candles:
        return False
    avg_volume = sum(c.volume for c in baseline_candles) / len(baseline_candles)
    return candles[-1].volume > avg_volume * btc_config.VOLUME_MULTIPLIER


def calculate_levels(
    direction: str,
    entry: float,
    range_high: float,
    range_low: float,
) -> tuple[float, float, float, float]:
    if direction == "LONG":
        sl_price = range_low * (1.0 - btc_config.SL_BUFFER)
        sl_distance = entry - sl_price
        tp1_price = entry + sl_distance * 1.5
        tp2_price = entry + sl_distance * btc_config.RR_RATIO
    else:
        sl_price = range_high * (1.0 + btc_config.SL_BUFFER)
        sl_distance = sl_price - entry
        tp1_price = entry - sl_distance * 1.5
        tp2_price = entry - sl_distance * btc_config.RR_RATIO
    return sl_price, tp1_price, tp2_price, sl_distance


def size_position(
    balance_usdt: float,
    entry_price: float,
    sl_distance: float,
) -> tuple[float, float, float]:
    risk_usd = balance_usdt * btc_config.RISK_PCT
    sl_distance_pct = sl_distance / entry_price
    if sl_distance_pct <= 0:
        raise ValueError(f"Invalid sl_distance_pct={sl_distance_pct}")
    notional_usd = risk_usd / sl_distance_pct
    qty_btc = notional_usd / entry_price
    return qty_btc, notional_usd, risk_usd


def detect_breakout(
    candles: list[Candle],
    balance_usdt: float,
) -> BreakoutSignal | None:
    if len(candles) < btc_config.CANDLE_FETCH_COUNT:
        return None

    range_high, range_low, is_valid = detect_consolidation(candles)
    if not is_valid:
        return None

    current_close = candles[-1].close
    long_trigger = range_high * (1.0 + btc_config.BREAKOUT_BUFFER)
    short_trigger = range_low * (1.0 - btc_config.BREAKOUT_BUFFER)

    if current_close > long_trigger:
        direction = "LONG"
    elif current_close < short_trigger:
        direction = "SHORT"
    else:
        return None

    if not confirm_volume(candles):
        return None

    entry = current_close
    sl_price, tp1_price, tp2_price, sl_distance = calculate_levels(
        direction, entry, range_high, range_low
    )
    qty_btc, notional_usd, risk_usd = size_position(balance_usdt, entry, sl_distance)

    return BreakoutSignal(
        direction=direction,
        entry_price=entry,
        range_high=range_high,
        range_low=range_low,
        sl_price=sl_price,
        tp1_price=tp1_price,
        tp2_price=tp2_price,
        sl_distance=sl_distance,
        qty_btc=qty_btc,
        notional_usd=notional_usd,
        risk_usd=risk_usd,
    )
