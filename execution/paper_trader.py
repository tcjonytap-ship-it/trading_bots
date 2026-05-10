from __future__ import annotations
from config import config
from polymarket.models import TradeSignal, SimulatedTrade
from storage import db
from reporting.logger import logger


class PaperTrader:
    def __init__(self) -> None:
        self._open_condition_ids: set[str] = set()
        self._reload_open_positions()

    def _reload_open_positions(self) -> None:
        open_trades = db.fetch_open_trades()
        self._open_condition_ids = {t.condition_id for t in open_trades}

    def can_open(self, signal: TradeSignal) -> tuple[bool, str]:
        open_trades = db.fetch_open_trades()
        if len(open_trades) >= config.MAX_OPEN_POSITIONS:
            return False, f"max open positions ({config.MAX_OPEN_POSITIONS}) reached"
        if signal.condition_id in self._open_condition_ids:
            return False, "already have a position in this market"
        return True, ""

    def execute(self, signal: TradeSignal) -> SimulatedTrade | None:
        ok, reason = self.can_open(signal)
        if not ok:
            logger.debug(f"Skipping signal [{signal.condition_id[:8]}]: {reason}")
            return None

        fill_price = getattr(signal, "fill_price", signal.market_price)
        if fill_price <= 0:
            fill_price = signal.market_price

        shares = signal.stake / fill_price

        trade = SimulatedTrade(
            condition_id=signal.condition_id,
            gamma_id=signal.gamma_id,
            question=signal.question,
            side=signal.side,
            token_id=signal.token_id,
            fill_price=fill_price,
            stake=signal.stake,
            shares=shares,
            est_prob=signal.est_prob,
            edge=signal.edge,
        )

        trade_id = db.insert_trade(trade)
        trade.id = trade_id
        self._open_condition_ids.add(signal.condition_id)

        logger.info(
            f"[PAPER TRADE] {signal.side} | {signal.question[:60]} | "
            f"fill={fill_price:.3f} stake=${signal.stake:.2f} "
            f"edge={signal.edge:+.3f}"
        )
        return trade

    def resolve(self, condition_id: str, yes_resolved: bool) -> None:
        open_trades = db.fetch_open_trades()
        for trade in open_trades:
            if trade.condition_id != condition_id:
                continue

            won = (trade.side == "BUY_YES" and yes_resolved) or (
                trade.side == "BUY_NO" and not yes_resolved
            )
            pnl = (trade.shares * 1.0 - trade.stake) if won else -trade.stake
            status = "won" if won else "lost"

            db.update_trade_status(trade.id, status, pnl)
            self._open_condition_ids.discard(condition_id)

            logger.info(
                f"[RESOLVED] {condition_id[:8]} | {status.upper()} | "
                f"pnl=${pnl:+.2f}"
            )

    def print_portfolio_summary(self) -> None:
        summary = db.get_portfolio_summary()
        total_pnl = summary["total_pnl"] or 0.0
        logger.info(
            f"Portfolio — open: {summary['open_count']} | "
            f"won: {summary['won_count']} | lost: {summary['lost_count']} | "
            f"PnL: ${total_pnl:+.2f} | exposure: ${summary['open_exposure'] or 0:.2f}"
        )
