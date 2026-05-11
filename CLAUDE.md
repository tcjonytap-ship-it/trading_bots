# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This repository contains **three independent trading bots** that run concurrently:

1. **Polymarket Paper-Trading Bot** (`main.py`) — Evaluates prediction markets on Polymarket, generates trade signals based on probability estimation and whale wallet tracking, and executes paper trades.
2. **BTC Breakout Bot** (`btc_main.py`) — Detects breakout patterns in BTC/USDT on Bybit using range analysis and executes leveraged real/paper trades with tight risk management.
3. **BTC Scalping Bot** (`scalp_main.py`) — Trades 5-minute BTC/USDT candles using EMA, RSI, ATR, and Supertrend indicators on Bybit, managing positions with partial take-profit targets.

Each bot runs independently with its own loop, database, and configuration.

## Setup & Running

### Prerequisites
- Python 3.10+
- Dependencies: `pip install -r requirements.txt`
- Environment configuration: Copy `.env.example` to `.env` and populate credentials

### Starting Bots
```bash
# Polymarket bot (runs indefinitely, respects SIGTERM/SIGINT)
python main.py

# BTC breakout bot (runs indefinitely with configurable check intervals)
python btc_main.py

# BTC scalping bot (runs indefinitely, 5m candle intervals)
python scalp_main.py

# On mobile (Termux), use tmux to keep bot running with screen off:
tmux new -s scalp
python3 scalp_main.py
# Ctrl+B, D to detach
```

### Analysis & Reporting
```bash
# Full P&L report for Polymarket bot
python pnl.py

# Report variants
python pnl.py --open              # open positions only
python pnl.py --closed            # closed trades only
python pnl.py --summary           # one-liner
python pnl.py --notify            # send to Slack
python pnl.py --summary --notify  # one-liner to Slack

# BTC breakout bot P&L
python btc_pnl.py
python btc_pnl.py --summary --notify

# BTC scalping bot P&L
python scalp_pnl.py
python scalp_pnl.py --summary --notify
```

## Architecture & Key Concepts

### Polymarket Bot (main.py)

**Flow:**
1. **Gamma API** fetches active prediction markets (config: `GAMMA_API_URL`)
2. **CLOB API** fetches order books for probability estimation (config: `CLOB_API_URL`)
3. **Whale wallet tracking** fetches top trader positions every `WHALE_DISCOVERY_HOURS` to detect large accumulation
4. **Probability estimation** combines market price, order book imbalance, price history, and whale positions
5. **Signal generation** evaluates edge (estimated prob - market price) against `MIN_EDGE` threshold
6. **Paper trading** executes positions limited by `MAX_OPEN_POSITIONS`
7. **Resolution checker** runs each iteration to close positions when markets resolve

**Key Files:**
- `config.py` — Global settings (endpoints, stake, edge threshold, whale discovery)
- `strategy/signal.py` — `evaluate_market()` returns `TradeSignal | None` based on edge
- `strategy/probability.py` — Probability estimation logic combining four signals
- `polymarket/gamma_client.py` — Market data fetching
- `polymarket/clob_client.py` — Order book and price history batching
- `polymarket/data_client.py` — Whale wallet discovery and position tracking
- `polymarket/resolution_checker.py` — Market resolution detection
- `execution/paper_trader.py` — `execute(signal) -> SimulatedTrade | None` manages portfolio
- `storage/db.py` — SQLite DB for signals and trades

**Paper Trading Model:**
- Uses fixed `DEFAULT_STAKE` per position
- Limits concurrent open positions to `MAX_OPEN_POSITIONS`
- Tracks open/closed trade history with resolution timestamps
- No actual wallet integration—simulated order fills

### BTC Breakout Bot (btc_main.py)

**Flow:**
1. Fetches latest candles (default 50, configurable via `BTC_CANDLE_FETCH_COUNT`)
2. Detects 20-candle range (configurable via `BTC_RANGE_LOOKBACK`)
3. Signals breakout when price exceeds range high/low + buffer (default 0.1% buffer)
4. Calculates SL/TP levels based on range width and `BTC_RR_RATIO` (default 3:1)
5. Checks volume confirmation (multiplier threshold)
6. Opens leveraged position with stop-loss and two take-profit targets
7. Manages position closes via `PositionManager` with partial TP1 at 50% risk, TP2 at remainder
8. Verifies fills asynchronously while managing loop

**Key Files:**
- `btc/config.py` — BTC-specific settings (leverage, risk %, timeframe, thresholds)
- `btc/breakout.py` — `detect_breakout()` analyzes candle range and returns `BreakoutSignal | None`
- `btc/exchange.py` — `ExchangeClient` wraps CCXT for real/paper trading
- `btc/position_manager.py` — `PositionManager` tracks open position state and manages SL/TP orders
- `btc/db.py` — SQLite DB for position history and fills
- `btc/models.py` — `BreakoutSignal` and `BtcPosition` Pydantic models

**Paper vs. Real Trading:**
- `BTC_PAPER_TRADING=true` simulates fills at market prices with initial `BTC_PAPER_BALANCE`
- Real trading requires valid Bybit API credentials and uses actual account leverage

**Position States:**
- `OPEN` — Entry filled, waiting for SL or TP1
- `HALF_CLOSED` — TP1 hit, second half risking at breakeven
- `CLOSED` — All quantity closed (SL or TP2)

### BTC Scalping Bot (scalp_main.py)

**Flow:**
1. Fetches 100 5-minute candles (configurable)
2. Computes indicators: EMA-9/21 (trend), RSI-14 (momentum), ATR-14 (volatility), Supertrend-10/3
3. **Long signal:** EMA-9 > EMA-21 AND RSI in range `[SCALP_RSI_LONG_MIN, SCALP_RSI_LONG_MAX]` AND price above Supertrend
4. **Short signal:** EMA-9 < EMA-21 AND RSI in range `[SCALP_RSI_SHORT_MIN, SCALP_RSI_SHORT_MAX]` AND price below Supertrend
5. Manages positions with staggered take-profits at `ATR * TP1_MULT` and `ATR * TP2_MULT`
6. SL placed at `ATR * SL_MULT`
7. Separate scan loop (check every 30s) and management loop (check every 5s)

**Key Files:**
- `scalping/config.py` — Scalp-specific thresholds (ATR multipliers, RSI ranges, indicator periods)
- `scalping/strategy.py` — `generate_signal()` combines indicator logic
- `scalping/indicators.py` — EMA, RSI, ATR, Supertrend calculations
- `scalping/position_manager.py` — `ScalpPositionManager` tracks open scalp positions
- `scalping/db.py` — Position and fill history
- `scalping/telegram.py` — Real-time trade notifications (optional)

**Shared Exchange:**
Both breakout and scalp bots share the same Bybit account (via `btc.exchange.ExchangeClient`). **Warning:** They trade the same BTC/USDT pair in one-way position mode, so they can interfere. Solution: use separate Bybit sub-accounts.

## Data Storage

All bots use **SQLite** for persistent state:
- `data/trades.db` — Polymarket trades and signals
- `data/btc_trades.db` — BTC breakout position history
- `data/scalp_trades.db` — BTC scalp position history

Logs rotate automatically (10 MB per file, 30-day retention):
- `logs/bot.log` — Polymarket bot
- `logs/btc_bot.log` — BTC breakout bot
- `logs/scalp_bot.log` — BTC scalping bot

## Logging & Monitoring

### Loguru Configuration
All bots use `loguru` with:
- **Console output:** colored, HH:mm:ss format
- **File output:** rotated, full timestamp and DEBUG level
- **Levels:** DEBUG (verbose), INFO (main flow), WARNING (edge cases), ERROR (failures)

### Common Log Patterns
```
<green>HH:mm:ss</green> | <level>INFO    </level> | Iteration complete — markets: N | signals: M | trades opened: K
<green>HH:mm:ss</green> | <level>ERROR   </level> | Unhandled error in iteration: <exc>
```

### Slack Notifications
Set `SLACK_WEBHOOK_URL` in `.env` to receive daily P&L reports via Slack (optional for all three bots).

## Key Development Patterns

### Async/Await
- Polymarket bot is **fully async** (asyncio); other bots use sync CCXT with blocking I/O
- Use `asyncio.gather()` for concurrent API calls where possible
- Graceful shutdown via SIGTERM/SIGINT handlers sets global `_shutdown` flag

### Pydantic Models
All data structures use Pydantic for validation:
- `polymarket/models.py` — `MarketSummary`, `OrderBook`, `TradeSignal`, `SimulatedTrade`
- `btc/models.py` — `Candle`, `BreakoutSignal`, `BtcPosition`
- `scalping/models.py` — `ScalpSignal`, `ScalpPosition`

Run field validators in `model_post_init()` for derived fields (timestamps, state transitions).

### Configuration Pattern
Each bot has its own `config.py` module that loads from `.env`:
```python
class Config:
    PARAM: type = float(os.getenv("PARAM", default_value))

config = Config()  # Singleton
```

Reference as `config.PARAM` throughout the codebase—centralizes tuning without code changes.

### Database Pattern
Each bot module has `db.py` with functions like:
- `init_db()` — Create schema on startup
- `insert_*()` — Append rows
- `fetch_*()` — Query with filters
- `update_*()` — Modify existing rows

Use context managers: `with _conn() as conn:` to auto-commit/rollback.

### Graceful Shutdown
All bots respond to SIGTERM/SIGINT:
```python
def _handle_signal(signum: int, frame: object) -> None:
    global _shutdown
    logger.info("Shutdown signal received — finishing current iteration...")
    _shutdown = True

# In main loop:
while not _shutdown:
    # do work
    if not _shutdown:
        await asyncio.sleep(interval)
```

## Common Modifications

### Tuning Entry/Exit Thresholds
- **Polymarket:** Adjust `MIN_EDGE` (probability threshold), `MAX_OPEN_POSITIONS`
- **Breakout:** Adjust `BTC_RANGE_LOOKBACK`, `BTC_BREAKOUT_BUFFER`, `BTC_RR_RATIO`
- **Scalp:** Adjust RSI ranges (`RSI_LONG_MIN/MAX`, `RSI_SHORT_MIN/MAX`), ATR multipliers

All in `.env` — no code changes needed.

### Adding New Probability Signals
1. Implement signal function in `strategy/probability.py`
2. Update `estimate_probability()` to weight and combine it
3. Adjust `MIN_EDGE` if needed based on empirical edge

### Adding New Technical Indicators
1. Add calculation to `scalping/indicators.py` (returns float or Supertrend object)
2. Update `generate_signal()` in `scalping/strategy.py` to use it
3. Tune thresholds in `scalping/config.py`

## Testing & Debugging

### Paper Trading
Both BTC bots support paper trading mode (`*_PAPER_TRADING=true`), simulating order fills without real capital. Start here for signal validation.

### Verbose Logging
Set `LOG_LEVEL=DEBUG` to see internal calculations (edge, probability components, position state transitions).

### Database Inspection
```bash
sqlite3 data/trades.db
sqlite3 data/btc_trades.db
sqlite3 data/scalp_trades.db

# Example queries:
SELECT condition_id, edge, acted_on, timestamp FROM signals ORDER BY timestamp DESC LIMIT 10;
SELECT id, direction, state, pnl_realized FROM positions WHERE state != 'CLOSED';
```

### Concurrent Bot Safety
Monitor logs for position conflicts when running multiple bots. Each bot has its own database, but Polymarket and BTC bots share a market (need sub-accounts).

## Dependencies

- **py-clob-client** — Polymarket CLOB API client
- **ccxt** — Exchange abstraction for Bybit (BTC bots)
- **httpx** — Async HTTP for Polymarket Gamma API and Slack webhooks
- **pydantic** — Data validation
- **python-dotenv** — Environment variable loading
- **loguru** — Structured logging

## Environment Variables Reference

### Common (Polymarket)
- `GAMMA_API_URL` — Polymarket market API
- `CLOB_API_URL` — Polymarket order book API
- `MIN_LIQUIDITY_USD`, `MIN_EDGE`, `DEFAULT_STAKE`, `MAX_OPEN_POSITIONS`
- `LOOP_INTERVAL_SECONDS`, `MARKETS_PAGE_SIZE`, `CLOB_BATCH_SIZE`
- `LOG_LEVEL`, `SLACK_WEBHOOK_URL`
- `WHALE_TOP_N`, `WHALE_MIN_TRADE_USD`, `WHALE_DISCOVERY_HOURS`

### BTC (Breakout & Scalp)
- `BYBIT_API_KEY`, `BYBIT_API_SECRET`
- `BTC_PAPER_TRADING`, `BTC_PAPER_BALANCE`, `BTC_LEVERAGE`, `BTC_RISK_PCT`
- `BTC_TIMEFRAME`, `BTC_RANGE_LOOKBACK`, `BTC_BREAKOUT_BUFFER`, `BTC_RR_RATIO`
- `SCALP_PAPER_TRADING`, `SCALP_LEVERAGE`, `SCALP_RISK_PCT`
- `SCALP_*_PERIOD`, `SCALP_*_MULT` (indicator thresholds)
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`

See `.env.example` for complete reference.
