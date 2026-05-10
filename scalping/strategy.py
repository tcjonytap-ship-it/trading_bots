from __future__ import annotations
from loguru import logger
from btc.models import Candle
from scalping.config import ScalpingConfig, scalping_config
from scalping.models import ScalpSignal
from scalping.indicators import ema, atr, rsi, supertrend


def generate_signal(
    candles: list[Candle],
    balance_usdt: float,
    config: ScalpingConfig = scalping_config,
) -> ScalpSignal | None:
    """
    Evaluate the last confirmed closed candle for a scalping entry.
    Returns ScalpSignal if all four conditions align, None otherwise.
    """
    if len(candles) < config.CANDLE_FETCH_COUNT:
        logger.debug(f"[SCALP] Not enough candles: {len(candles)}/{config.CANDLE_FETCH_COUNT}")
        return None

    closes = [c.close for c in candles]
    volumes = [c.volume for c in candles]

    ema_fast_vals = ema(closes, config.EMA_FAST)
    ema_slow_vals = ema(closes, config.EMA_SLOW)
    atr_values = atr(candles, config.ATR_PERIOD)
    rsi_values = rsi(closes, config.RSI_PERIOD)
    st = supertrend(candles, config.SUPERTREND_PERIOD, config.SUPERTREND_MULTIPLIER)

    if any(v is None for v in [
        ema_fast_vals[-1], ema_slow_vals[-1], atr_values[-1], rsi_values[-1], st[-1]
    ]):
        logger.debug("[SCALP] Indicators warming up — skipping")
        return None

    current_atr: float = atr_values[-1]
    current_rsi: float = rsi_values[-1]
    current_ema_fast: float = ema_fast_vals[-1]
    current_ema_slow: float = ema_slow_vals[-1]
    st_bar: dict = st[-1]

    # Volume: compare last candle to rolling average over ATR lookback window
    vol_window = volumes[-(config.ATR_PERIOD + 1):-1]
    avg_volume = sum(vol_window) / len(vol_window) if vol_window else 0.0
    volume_ok = candles[-1].volume > avg_volume * config.VOLUME_MULTIPLIER

    logger.debug(
        f"[SCALP] Check | ST={st_bar['trend']} flip={st_bar['flipped']} | "
        f"EMA9={current_ema_fast:.1f} EMA21={current_ema_slow:.1f} | "
        f"RSI={current_rsi:.1f} | ATR={current_atr:.1f} | vol_ok={volume_ok}"
    )

    long_ok = (
        st_bar["trend"] == "BULLISH"
        and current_ema_fast > current_ema_slow
        and config.RSI_LONG_MIN <= current_rsi <= config.RSI_LONG_MAX
        and volume_ok
    )
    short_ok = (
        st_bar["trend"] == "BEARISH"
        and current_ema_fast < current_ema_slow
        and config.RSI_SHORT_MIN <= current_rsi <= config.RSI_SHORT_MAX
        and volume_ok
    )

    if not long_ok and not short_ok:
        return None

    direction = "LONG" if long_ok else "SHORT"
    entry = candles[-1].close

    if direction == "LONG":
        sl_price = entry - config.SL_ATR_MULT * current_atr
        tp1_price = entry + config.TP1_ATR_MULT * current_atr
        tp2_price = entry + config.TP2_ATR_MULT * current_atr
    else:
        sl_price = entry + config.SL_ATR_MULT * current_atr
        tp1_price = entry - config.TP1_ATR_MULT * current_atr
        tp2_price = entry - config.TP2_ATR_MULT * current_atr

    sl_distance = abs(entry - sl_price)
    if sl_distance <= 0:
        logger.warning("[SCALP] sl_distance is zero — skipping")
        return None

    risk_usd = balance_usdt * config.RISK_PCT
    sl_pct = sl_distance / entry
    notional_usd = risk_usd / sl_pct
    # Guard against outsized positions in near-zero volatility
    notional_usd = min(notional_usd, balance_usdt * 10)
    qty_btc = notional_usd / entry

    logger.info(
        f"[SCALP] Signal {direction} | entry={entry:.2f} | "
        f"SL={sl_price:.2f} | TP1={tp1_price:.2f} | TP2={tp2_price:.2f} | "
        f"ATR={current_atr:.2f} | RSI={current_rsi:.1f} | risk=${risk_usd:.2f}"
    )

    return ScalpSignal(
        direction=direction,
        entry_price=entry,
        sl_price=sl_price,
        tp1_price=tp1_price,
        tp2_price=tp2_price,
        sl_distance=sl_distance,
        atr=current_atr,
        rsi=current_rsi,
        qty_btc=qty_btc,
        notional_usd=notional_usd,
        risk_usd=risk_usd,
        candle_ts=candles[-1].timestamp,
    )
