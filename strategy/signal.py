from __future__ import annotations
from config import config
from polymarket.models import MarketSummary, OrderBook, TradeSignal
from strategy.signals.price_history import PriceCandle
from strategy.probability import estimate_probability


def evaluate_market(
    market: MarketSummary,
    order_book: OrderBook,
    candles: list[PriceCandle] | None = None,
    whale_data: dict[str, dict[str, float]] | None = None,
) -> TradeSignal | None:
    """Return a TradeSignal if we have sufficient edge, else None."""
    if not market.accepting_orders:
        return None

    if order_book.spread > 0.20:
        return None

    est_prob = estimate_probability(market, order_book, candles, whale_data)

    # Try YES side
    yes_edge = est_prob - market.yes_price
    if yes_edge >= config.MIN_EDGE:
        fill_price = order_book.best_ask if order_book.best_ask > 0 else market.yes_price
        return TradeSignal(
            condition_id=market.condition_id,
            gamma_id=market.gamma_id,
            question=market.question,
            side="BUY_YES",
            token_id=market.yes_token_id,
            market_price=market.yes_price,
            est_prob=est_prob,
            edge=yes_edge,
            stake=config.DEFAULT_STAKE,
            fill_price=fill_price,
        )

    # Try NO side: est prob of NO = 1 - est_prob
    no_est_prob = 1.0 - est_prob
    no_edge = no_est_prob - market.no_price
    if no_edge >= config.MIN_EDGE:
        fill_price = order_book.best_ask if order_book.best_ask > 0 else market.no_price
        return TradeSignal(
            condition_id=market.condition_id,
            gamma_id=market.gamma_id,
            question=market.question,
            side="BUY_NO",
            token_id=market.no_token_id,
            market_price=market.no_price,
            est_prob=no_est_prob,
            edge=no_edge,
            stake=config.DEFAULT_STAKE,
            fill_price=fill_price,
        )

    return None
