from __future__ import annotations
from datetime import datetime
from loguru import logger
from btc.exchange import ExchangeClient
from scalping.models import ScalpPosition, ScalpSignal
from scalping.config import scalping_config
import scalping.db as scalp_db
from scalping.telegram import notify


class ScalpPositionManager:
    def __init__(self, exchange: ExchangeClient) -> None:
        self._exchange = exchange
        self._position: ScalpPosition | None = None

    async def load_state(self) -> int:
        """
        Restore any open/half-closed position from DB after a restart.
        Returns the candle_ts of the restored position (or 0) so the scan
        loop can seed last_candle_ts and avoid re-entry on the same candle.
        """
        pos = scalp_db.fetch_open_position()
        if pos:
            self._position = pos
            logger.info(
                f"[SCALP] Restored position | {pos.direction} | "
                f"entry={pos.entry_price:.2f} | state={pos.state}"
            )
            return pos.candle_ts
        return 0

    def has_open_position(self) -> bool:
        return self._position is not None and self._position.state != "CLOSED"

    async def open_position(self, signal: ScalpSignal) -> bool:
        order_id = await self._exchange.open_position(
            direction=signal.direction,
            qty_btc=signal.qty_btc,
        )
        if order_id is None:
            logger.warning("[SCALP] Exchange order failed — skipping signal")
            return False

        position = ScalpPosition(
            direction=signal.direction,
            entry_price=signal.entry_price,
            qty_btc=signal.qty_btc,
            qty_remaining=signal.qty_btc,
            sl_price=signal.sl_price,
            tp1_price=signal.tp1_price,
            tp2_price=signal.tp2_price,
            sl_distance=signal.sl_distance,
            atr=signal.atr,
            notional_usd=signal.notional_usd,
            risk_usd=signal.risk_usd,
            candle_ts=signal.candle_ts,
            exchange_order_id=order_id,
        )
        position.id = scalp_db.insert_position(position)
        self._position = position

        mode = "PAPER" if scalping_config.PAPER_TRADING else "LIVE"
        logger.info(
            f"[SCALP][{mode}] Opened {signal.direction} | "
            f"entry={signal.entry_price:.2f} | qty={signal.qty_btc:.6f} BTC | "
            f"SL={signal.sl_price:.2f} | TP1={signal.tp1_price:.2f} | "
            f"TP2={signal.tp2_price:.2f} | risk=${signal.risk_usd:.2f}"
        )
        notify(
            f"<b>[SCALP {mode}] {signal.direction} OPENED</b>\n"
            f"Entry: <code>${signal.entry_price:,.2f}</code>\n"
            f"SL: <code>${signal.sl_price:,.2f}</code>\n"
            f"TP1: <code>${signal.tp1_price:,.2f}</code>\n"
            f"TP2: <code>${signal.tp2_price:,.2f}</code>\n"
            f"Risk: <code>${signal.risk_usd:.2f}</code> | ATR: <code>{signal.atr:.2f}</code>"
        )
        return True

    async def manage_position(self) -> None:
        if not self.has_open_position():
            return

        pos = self._position
        current_price = await self._exchange.get_current_price()
        if current_price is None:
            logger.warning("[SCALP] Could not fetch price — skipping tick")
            return

        logger.debug(
            f"[SCALP] Tick | price={current_price:.2f} | state={pos.state} | "
            f"SL={pos.sl_price:.2f} | TP1={pos.tp1_price:.2f} | TP2={pos.tp2_price:.2f}"
        )

        if pos.state == "OPEN":
            await self._check_open(pos, current_price)
        elif pos.state == "HALF_CLOSED":
            await self._check_half_closed(pos, current_price)

    async def _check_open(self, pos: ScalpPosition, price: float) -> None:
        hit_sl = (
            (pos.direction == "LONG" and price <= pos.sl_price) or
            (pos.direction == "SHORT" and price >= pos.sl_price)
        )
        hit_tp1 = (
            (pos.direction == "LONG" and price >= pos.tp1_price) or
            (pos.direction == "SHORT" and price <= pos.tp1_price)
        )
        if hit_sl:
            await self._execute_full_close(pos, price, reason="SL")
        elif hit_tp1:
            await self._execute_partial_close(pos, price)

    async def _check_half_closed(self, pos: ScalpPosition, price: float) -> None:
        hit_sl = (
            (pos.direction == "LONG" and price <= pos.sl_price) or
            (pos.direction == "SHORT" and price >= pos.sl_price)
        )
        hit_tp2 = (
            (pos.direction == "LONG" and price >= pos.tp2_price) or
            (pos.direction == "SHORT" and price <= pos.tp2_price)
        )
        if hit_sl:
            await self._execute_full_close(pos, price, reason="SL-BE")
        elif hit_tp2:
            await self._execute_full_close(pos, price, reason="TP2")

    async def _execute_partial_close(self, pos: ScalpPosition, price: float) -> None:
        close_qty = pos.qty_btc / 2.0
        order_id = await self._exchange.close_partial(
            direction=pos.direction,
            qty_btc=close_qty,
            reason="TP1",
        )
        if order_id is None:
            logger.warning("[SCALP] TP1 partial close failed — will retry next tick")
            return

        pnl = _calc_pnl(pos.direction, pos.entry_price, price, close_qty)
        pos.qty_remaining -= close_qty
        pos.sl_price = pos.entry_price
        pos.state = "HALF_CLOSED"
        pos.pnl_realized += pnl

        scalp_db.update_position(pos)
        logger.info(
            f"[SCALP] TP1 hit | closed {close_qty:.6f} BTC @ {price:.2f} | "
            f"pnl=${pnl:+.2f} | SL → breakeven {pos.entry_price:.2f}"
        )
        notify(
            f"<b>[SCALP] TP1 HIT ✅</b> — {pos.direction}\n"
            f"Exit: <code>${price:,.2f}</code>  PnL: <code>${pnl:+.2f}</code>\n"
            f"SL moved to breakeven <code>${pos.entry_price:,.2f}</code>"
        )

    async def _execute_full_close(
        self,
        pos: ScalpPosition,
        price: float,
        reason: str,
    ) -> None:
        order_id = await self._exchange.close_partial(
            direction=pos.direction,
            qty_btc=pos.qty_remaining,
            reason=reason,
        )
        if order_id is None:
            logger.error(
                f"[SCALP] {reason} close FAILED for {pos.qty_remaining:.6f} BTC — "
                "MANUAL INTERVENTION REQUIRED"
            )
            notify(
                f"<b>[SCALP] ⚠️ CLOSE FAILED — MANUAL ACTION NEEDED</b>\n"
                f"Reason: {reason} | Side: {pos.direction}\n"
                f"Qty: {pos.qty_remaining:.6f} BTC @ market"
            )
            return

        pnl = _calc_pnl(pos.direction, pos.entry_price, price, pos.qty_remaining)
        pos.pnl_realized += pnl
        pos.state = "CLOSED"
        pos.closed_at = datetime.utcnow()
        pos.close_reason = reason

        scalp_db.close_position(pos)
        self._position = None

        icon = "✅" if pos.pnl_realized > 0 else "❌"
        logger.info(
            f"[SCALP] CLOSED | reason={reason} | exit={price:.2f} | "
            f"total_pnl=${pos.pnl_realized:+.2f}"
        )
        notify(
            f"<b>[SCALP] {icon} CLOSED ({reason})</b> — {pos.direction}\n"
            f"Exit: <code>${price:,.2f}</code>\n"
            f"Total PnL: <code>${pos.pnl_realized:+.2f}</code>"
        )


def _calc_pnl(direction: str, entry: float, exit_price: float, qty: float) -> float:
    if direction == "LONG":
        return (exit_price - entry) * qty
    return (entry - exit_price) * qty
