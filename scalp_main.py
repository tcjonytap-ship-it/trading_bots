"""
BTC 5-minute scalping bot.
Run: python3 scalp_main.py

On mobile (Termux):
    pkg install tmux
    tmux new -s scalp
    python3 scalp_main.py
    # Ctrl+B, D to detach — keeps running with screen off

WARNING: Both this bot and btc_main.py trade BTC/USDT:USDT on the same Bybit account.
In one-way position mode they share a net position. Use a Bybit sub-account to isolate
the scalping bot from the breakout bot.
"""
from __future__ import annotations
import asyncio
import signal as _signal
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from loguru import logger
from scalping.config import scalping_config
import scalping.db as scalp_db
from btc.exchange import ExchangeClient
from scalping.strategy import generate_signal
from scalping.position_manager import ScalpPositionManager

_shutdown = False


def _handle_signal(signum: int, frame: object) -> None:
    global _shutdown
    logger.info("[SCALP] Shutdown signal received — finishing current cycle...")
    _shutdown = True


def _configure_logging() -> None:
    scalping_config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logger.remove()
    logger.add(
        sys.stdout,
        level=scalping_config.LOG_LEVEL,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )
    logger.add(
        scalping_config.LOG_PATH,
        level="DEBUG",
        rotation="10 MB",
        retention="30 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        encoding="utf-8",
    )


async def management_loop(manager: ScalpPositionManager) -> None:
    """Checks SL/TP every MANAGE_INTERVAL seconds while a position is open."""
    while not _shutdown and manager.has_open_position():
        await manager.manage_position()
        if manager.has_open_position():
            await asyncio.sleep(scalping_config.MANAGE_INTERVAL)


async def _run(
    exchange: ExchangeClient,
    manager: ScalpPositionManager,
    initial_last_candle_ts: int,
) -> None:
    """
    Scan loop: every SCAN_INTERVAL seconds check for a new 5m closed candle.

    Double-entry guard: last_candle_ts tracks the ms timestamp of the last candle
    we acted on. A new signal is only generated when candles[-1].timestamp is newer.
    After a crash, initial_last_candle_ts seeds this from the recovered position.
    """
    mgmt_task: asyncio.Task | None = None
    last_candle_ts: int = initial_last_candle_ts

    while not _shutdown:
        try:
            if manager.has_open_position():
                logger.debug("[SCALP] Position active — skipping scan")
            else:
                candles = await exchange.get_ohlcv(limit=scalping_config.CANDLE_FETCH_COUNT)
                if not candles:
                    logger.warning("[SCALP] No candles returned from exchange")
                else:
                    newest_ts = candles[-1].timestamp
                    if newest_ts <= last_candle_ts:
                        logger.debug(f"[SCALP] No new 5m candle yet (ts={newest_ts})")
                    else:
                        last_candle_ts = newest_ts
                        balance = await exchange.get_balance_usdt()
                        if balance <= 0:
                            logger.warning(f"[SCALP] Balance={balance} — skipping scan")
                        else:
                            signal = generate_signal(candles, balance)
                            if signal:
                                opened = await manager.open_position(signal)
                                if opened and (mgmt_task is None or mgmt_task.done()):
                                    mgmt_task = asyncio.create_task(
                                        management_loop(manager),
                                        name="scalp-management",
                                    )
                            else:
                                logger.debug("[SCALP] No signal on this candle")

        except Exception as exc:
            logger.exception(f"[SCALP] Unhandled error in scan loop: {exc}")

        if not _shutdown:
            await asyncio.sleep(scalping_config.SCAN_INTERVAL)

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

    scalp_db.init_db()

    logger.info(
        f"[SCALP] Bot starting | exchange={scalping_config.EXCHANGE_ID} | "
        f"symbol={scalping_config.SYMBOL} | tf={scalping_config.TIMEFRAME} | "
        f"paper={scalping_config.PAPER_TRADING} | leverage={scalping_config.LEVERAGE}x | "
        f"risk={scalping_config.RISK_PCT * 100:.1f}%"
    )

    async with ExchangeClient(scalping_config) as exchange:
        await exchange.setup()
        manager = ScalpPositionManager(exchange)
        recovered_candle_ts = await manager.load_state()

        if manager.has_open_position():
            logger.info("[SCALP] Crash recovery: restarting management loop")
            asyncio.create_task(management_loop(manager), name="scalp-mgmt-recovery")

        await _run(exchange, manager, recovered_candle_ts)

    logger.info("[SCALP] Bot stopped cleanly.")


if __name__ == "__main__":
    asyncio.run(main())
