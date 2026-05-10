from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, field_validator
import json


class MarketSummary(BaseModel):
    condition_id: str
    gamma_id: str | None = None  # Gamma numeric id, used for direct resolution lookup
    question: str
    yes_token_id: str
    no_token_id: str
    yes_price: float        # 0.0 – 1.0 implied probability of YES
    no_price: float
    liquidity: float        # USD
    volume: float           # USD
    end_date_iso: str | None = None
    accepting_orders: bool = True

    @field_validator("yes_price", "no_price", mode="before")
    @classmethod
    def coerce_price(cls, v: object) -> float:
        return float(v) if v is not None else 0.5


class OrderBook(BaseModel):
    token_id: str
    best_bid: float         # highest bid price (0–1)
    best_ask: float         # lowest ask price (0–1)
    bid_depth: float        # total USD available on bid side
    ask_depth: float        # total USD available on ask side

    @property
    def mid(self) -> float:
        if self.best_bid == 0 and self.best_ask == 0:
            return 0.5
        if self.best_bid == 0:
            return self.best_ask
        if self.best_ask == 0:
            return self.best_bid
        return (self.best_bid + self.best_ask) / 2

    @property
    def spread(self) -> float:
        return max(0.0, self.best_ask - self.best_bid)


class TradeSignal(BaseModel):
    condition_id: str
    gamma_id: str | None = None
    question: str
    side: Literal["BUY_YES", "BUY_NO"]
    token_id: str
    market_price: float     # current market price of the token we're buying
    fill_price: float       # best ask at signal time (used as simulated fill)
    est_prob: float         # our estimated true probability
    edge: float             # est_prob - market_price (positive = we have edge)
    stake: float            # USD to commit
    timestamp: datetime = None

    def model_post_init(self, _: object) -> None:
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class SimulatedTrade(BaseModel):
    id: int | None = None
    condition_id: str
    gamma_id: str | None = None
    question: str
    side: Literal["BUY_YES", "BUY_NO"]
    token_id: str
    fill_price: float
    stake: float
    shares: float           # stake / fill_price
    est_prob: float
    edge: float
    status: Literal["open", "won", "lost", "cancelled"] = "open"
    pnl: float | None = None
    opened_at: datetime = None
    closed_at: datetime | None = None

    def model_post_init(self, _: object) -> None:
        if self.opened_at is None:
            self.opened_at = datetime.utcnow()
