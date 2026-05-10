"""
BTC breakout trading bot.
Run with: python btc_main.py
"""
from __future__ import annotations
import asyncio
import signal as _signal
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from loguru import logger
from btc.config import btc_config
import btc.db as btc_db
from btc.exchange import ExchangeClient
from btc.breakout import detect_breakout
from btc.position_manager import PositionManager

_shutdown = False


def _handle_signal(signum: int, frame: object) -> None:
    global _shutdown
    logger.info("[BTC] Shutdown signal received — finishing current cycle...")
    _shutdown = True


def _configure_logging() -> None:
    btc_config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(
        sys.stdout,
        level=btc_config.LOG_LEVEL,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )
    logger.add(
        btc_config.LOG_PATH,
        level="DEBUG",
        rotation="10 MB",
        retention="30 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        encoding="utf-8",
    )


async def management_loop(manager: PositionManager) -> None:
    while not _shutdown and manager.has_open_position():
        await manager.manage_position()
        if manager.has_open_position():
            await asyncio.sleep(btc_config.CHECK_INTERVAL)


async def scan_loop(exchange: ExchangeClient, manager: PositionManager) -> None:
    mgmt_task: asyncio.Task | None = None

    while not _shutdown:
        try:
            if manager.has_open_position():
                logger.debug("[BTC] Position active — skipping breakout scan")
            else:
                candles = await exchange.get_ohlcv(limit=btc_config.CANDLE_FETCH_COUNT)
                if not candles:
                    logger.warning("[BTC] No candles returned from exchange")
                else:
                    balance = await exchange.get_balance_usdt()
                    if balance <= 0:
                        logger.warning(f"[BTC] Balance is {balance} — skipping scan")
                    else:
                        signal = detect_breakout(candles, balance)
                        if signal:
                            logger.info(
                                f"[BTC] Breakout | {signal.direction} | "
                                f"entry={signal.entry_price:.2f} | "
                                f"range=[{signal.range_low:.2f}, {signal.range_high:.2f}] | "
                                f"SL={signal.sl_price:.2f} | TP1={signal.tp1_price:.2f} | "
                                f"TP2={signal.tp2_price:.2f} | risk=${signal.risk_usd:.2f}"
                            )
                            opened = await manager.open_position(signal)
                            if opened and (mgmt_task is None or mgmt_task.done()):
                                mgmt_task = asyncio.create_task(
                                    management_loop(manager),
                                    name="btc-management",
                                )
                        else:
                            logger.debug("[BTC] No breakout signal this scan")

        except Exception as exc:
            logger.exception(f"[BTC] Unhandled error in scan loop: {exc}")

        if not _shutdown:
            logger.debug(f"[BTC] Sleeping {btc_config.LOOP_INTERVAL}s until next scan")
            await asyncio.sleep(btc_config.LOOP_INTERVAL)

    if mgmt_task and not mgmt_task.done():
        mgmt_task.cancel()
        try:
            await mgmt_task
        except asyncio.CancelledError:
            pass


async def main() -> None:
    _signal.signal(_signal.SIGTERM, _handle_signal)
    _signal.signal(_signal.SIGINT, _handle_signal)
    _configure_logging()

    btc_db.init_db()

    logger.info(
        f"[BTC] Bot starting | exchange={btc_config.EXCHANGE_ID} | "
        f"symbol={btc_config.SYMBOL} | tf={btc_config.TIMEFRAME} | "
        f"paper={btc_config.PAPER_TRADING} | leverage={btc_config.LEVERAGE}x | "
        f"risk={btc_config.RISK_PCT * 100:.1f}% | RR={btc_config.RR_RATIO:.0f}:1"
    )

    async with ExchangeClient(btc_config) as exchange:
        await exchange.setup()
        manager = PositionManager(exchange)
        await manager.load_state()

        if manager.has_open_position():
            asyncio.create_task(management_loop(manager), name="btc-management-recovery")

        await scan_loop(exchange, manager)

    logger.info("[BTC] Bot stopped cleanly.")


if __name__ == "__main__":
    asyncio.run(main())
