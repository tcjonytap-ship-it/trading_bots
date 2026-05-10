"""
Multi-signal probability estimator.

Combines four independent signals:
  1. Order book mid weighted by depth
  2. Recent price history: VWAP + momentum
  3. Calibration correction (Platt scaling for prediction market bias)
  4. Whale tracker: aggregate positioning of top traders by volume

Each signal produces an estimate + a confidence score (0..1).
The final estimate is a confidence-weighted blend, then spread-shrunk.
"""
from __future__ import annotations
from polymarket.models import MarketSummary, OrderBook
from strategy.signals.order_book import order_book_signal
from strategy.signals.price_history import (
    PriceCandle,
    price_history_signal,
    momentum_adjusted_price,
)
from strategy.signals.calibration import calibrate, spread_shrinkage
from strategy.signals.whale_tracker import whale_signal

# Existing three signals scaled by 0.80 to make room for whale at 0.20.
W_ORDER_BOOK   = 0.40
W_HISTORY      = 0.28
W_MARKET_PRIOR = 0.12
W_WHALE        = 0.20


def estimate_probability(
    market: MarketSummary,
    order_book: OrderBook,
    candles: list[PriceCandle] | None = None,
    whale_data: dict[str, dict[str, float]] | None = None,
) -> float:
    """
    Returns an estimated true probability for the YES outcome.

    candles:    5-min price history for the YES token (optional).
    whale_data: aggregated whale positions from DataClient (optional).
                Format: {condition_id: {token_id: usd_value}}
    """
    # --- Signal 1: order book ---
    ob_signal, ob_confidence = order_book_signal(order_book)

    # --- Signal 2: price history momentum ---
    history_signal = price_history_signal(candles) if candles else None
    if history_signal is not None:
        hist_estimate = momentum_adjusted_price(ob_signal, history_signal)
        hist_confidence = history_signal.confidence
        # Volatile market → history less predictive of near-term direction
        if history_signal.volatility > 0.05:
            hist_confidence *= 0.5
    else:
        hist_estimate = ob_signal
        hist_confidence = 0.0

    # --- Signal 3: market price prior (Gamma API last price) ---
    prior = market.yes_price
    prior_confidence = 0.3   # always a weak signal

    # --- Signal 4: whale money flow ---
    if whale_data is not None:
        w_signal, w_confidence = whale_signal(
            market.condition_id,
            market.yes_token_id,
            market.no_token_id,
            whale_data,
        )
    else:
        w_signal, w_confidence = 0.5, 0.0

    # --- Confidence-weighted blend ---
    total_w = (
        W_ORDER_BOOK * ob_confidence
        + W_HISTORY * hist_confidence
        + W_MARKET_PRIOR * prior_confidence
        + W_WHALE * w_confidence
    )

    if total_w == 0:
        blended = prior
    else:
        blended = (
            W_ORDER_BOOK * ob_confidence * ob_signal
            + W_HISTORY * hist_confidence * hist_estimate
            + W_MARKET_PRIOR * prior_confidence * prior
            + W_WHALE * w_confidence * w_signal
        ) / total_w

    # --- Calibration correction ---
    calibrated = calibrate(blended)

    # --- Spread shrinkage: wide spread = more uncertain, pull toward 0.5 ---
    final = spread_shrinkage(calibrated, order_book.spread)

    return round(float(final), 6)
