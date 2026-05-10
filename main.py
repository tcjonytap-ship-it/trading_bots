"""
Polymarket paper-trading bot.
Loop: fetch active markets → get order books → estimate probabilities → signal → paper trade.
Resolution checker runs every iteration against open positions.
Whale tracker refreshes top-trader wallets every WHALE_DISCOVERY_HOURS, then
fetches their current positions each iteration to feed Signal 4.
"""
import asyncio
import signal as _signal
import time
from config import config
from polymarket.gamma_client import GammaClient
from polymarket.clob_client import ClobClient
from polymarket.data_client import DataClient
from polymarket.resolution_checker import ResolutionChecker
from strategy.signal import evaluate_market
from execution.paper_trader import PaperTrader
from storage import db
from reporting.logger import logger

_shutdown = False


def _handle_sigterm(signum, frame):
    global _shutdown
    logger.info("Shutdown signal received — finishing current iteration...")
    _shutdown = True


async def run_iteration(
    gamma: GammaClient,
    clob: ClobClient,
    data: DataClient,
    trader: PaperTrader,
    resolver: ResolutionChecker,
    whale_wallets: list[str],
) -> None:
    # Fetch markets, resolve open positions, and pull whale data concurrently
    markets, resolved_count, whale_data = await asyncio.gather(
        gamma.get_active_markets(),
        resolver.check_and_resolve(trader),
        data.fetch_whale_positions(whale_wallets),
    )

    if resolved_count:
        logger.info(f"Resolved {resolved_count} position(s) this iteration")

    if not markets:
        logger.warning("No markets returned from Gamma API")
        return

    whale_markets = len(whale_data)
    logger.debug(f"Whale data covers {whale_markets} markets across {len(whale_wallets)} wallets")

    yes_token_ids = [m.yes_token_id for m in markets]

    order_books, price_histories = await asyncio.gather(
        clob.get_order_books_batch(yes_token_ids),
        clob.get_price_histories_batch(yes_token_ids),
    )

    signal_count = 0
    trade_count = 0

    for market in markets:
        book = order_books.get(market.yes_token_id)
        if book is None:
            continue

        candles = price_histories.get(market.yes_token_id)
        signal = evaluate_market(market, book, candles, whale_data)
        if signal is None:
            continue

        signal_count += 1
        db.insert_signal(signal, acted_on=True)

        trade = trader.execute(signal)
        if trade:
            trade_count += 1

    logger.info(
        f"Iteration complete — markets: {len(markets)} | "
        f"signals: {signal_count} | trades opened: {trade_count} | resolved: {resolved_count} | "
        f"whale markets: {whale_markets}"
    )
    trader.print_portfolio_summary()


async def main() -> None:
    _signal.signal(_signal.SIGTERM, _handle_sigterm)
    _signal.signal(_signal.SIGINT, _handle_sigterm)

    db.init_db()
    gamma = GammaClient()
    clob = ClobClient()
    data = DataClient()
    trader = PaperTrader()
    resolver = ResolutionChecker()

    discovery_interval = config.WHALE_DISCOVERY_HOURS * 3600
    whale_wallets: list[str] = []
    last_discovery: float = 0.0

    logger.info(
        f"Bot started | interval={config.LOOP_INTERVAL_SECONDS}s | "
        f"min_edge={config.MIN_EDGE} | stake=${config.DEFAULT_STAKE} | "
        f"whale_top_n={config.WHALE_TOP_N}"
    )

    while not _shutdown:
        # Refresh whale wallet list on first run and every WHALE_DISCOVERY_HOURS
        if time.monotonic() - last_discovery >= discovery_interval:
            whale_wallets = await data.fetch_top_wallets(
                n=config.WHALE_TOP_N,
                min_trade_usd=config.WHALE_MIN_TRADE_USD,
            )
            last_discovery = time.monotonic()

        try:
            await run_iteration(gamma, clob, data, trader, resolver, whale_wallets)
        except Exception as exc:
            logger.exception(f"Unhandled error in iteration: {exc}")

        if not _shutdown:
            logger.debug(f"Sleeping {config.LOOP_INTERVAL_SECONDS}s...")
            await asyncio.sleep(config.LOOP_INTERVAL_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
