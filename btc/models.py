from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, field_validator


class Candle(BaseModel):
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class BreakoutSignal(BaseModel):
    direction: Literal["LONG", "SHORT"]
    entry_price: float
    range_high: float
    range_low: float
    sl_price: float
    tp1_price: float
    tp2_price: float
    sl_distance: float
    qty_btc: float
    notional_usd: float
    risk_usd: float
    timestamp: datetime | None = None

    def model_post_init(self, _: object) -> None:
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class BtcPosition(BaseModel):
    id: int | None = None
    direction: Literal["LONG", "SHORT"]
    entry_price: float
    qty_btc: float
    qty_remaining: float
    sl_price: float
    tp1_price: float
    tp2_price: float
    sl_distance: float
    notional_usd: float
    risk_usd: float
    state: Literal["OPEN", "HALF_CLOSED", "CLOSED"] = "OPEN"
    pnl_realized: float = 0.0
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    exchange_order_id: str | None = None

    def model_post_init(self, _: object) -> None:
        if self.opened_at is None:
            self.opened_at = datetime.utcnow()

    @field_validator("qty_btc", "qty_remaining", "sl_distance", "risk_usd", mode="before")
    @classmethod
    def must_be_non_negative(cls, v: object) -> float:
        val = float(v)
        if val < 0:
            raise ValueError(f"Value must be non-negative, got {val}")
        return val
