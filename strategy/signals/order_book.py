from __future__ import annotations
from polymarket.models import OrderBook

DEPTH_CAP_USD = 5_000.0


def order_book_signal(book: OrderBook) -> tuple[float, float]:
    """
    Returns (signal, confidence) where:
      signal     = depth-weighted mid price
      confidence = 0..1 based on total depth vs DEPTH_CAP
    """
    mid = book.mid
    depth = book.bid_depth + book.ask_depth
    confidence = min(depth, DEPTH_CAP_USD) / DEPTH_CAP_USD
    return mid, confidence
