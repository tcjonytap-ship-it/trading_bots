from __future__ import annotations
import os
from pathlib import Path


class BtcConfig:
    EXCHANGE_ID: str = os.getenv("BTC_EXCHANGE_ID", "bybit")
    API_KEY: str = os.getenv("BYBIT_API_KEY", "")
    API_SECRET: str = os.getenv("BYBIT_API_SECRET", "")
    SYMBOL: str = os.getenv("BTC_SYMBOL", "BTC/USDT:USDT")

    PAPER_TRADING: bool = os.getenv("BTC_PAPER_TRADING", "true").lower() == "true"
    PAPER_BALANCE: float = float(os.getenv("BTC_PAPER_BALANCE", 10000))

    LEVERAGE: int = int(os.getenv("BTC_LEVERAGE", 10))
    RISK_PCT: float = float(os.getenv("BTC_RISK_PCT", 0.01))
    RR_RATIO: float = float(os.getenv("BTC_RR_RATIO", 3.0))

    TIMEFRAME: str = os.getenv("BTC_TIMEFRAME", "1h")
    CANDLE_FETCH_COUNT: int = int(os.getenv("BTC_CANDLE_FETCH_COUNT", 50))
    RANGE_LOOKBACK: int = int(os.getenv("BTC_RANGE_LOOKBACK", 20))
    MAX_RANGE_PCT: float = float(os.getenv("BTC_MAX_RANGE_PCT", 0.04))
    BREAKOUT_BUFFER: float = float(os.getenv("BTC_BREAKOUT_BUFFER", 0.001))
    SL_BUFFER: float = float(os.getenv("BTC_SL_BUFFER", 0.002))
    VOLUME_MULTIPLIER: float = float(os.getenv("BTC_VOLUME_MULTIPLIER", 1.5))

    CHECK_INTERVAL: int = int(os.getenv("BTC_CHECK_INTERVAL", 30))
    LOOP_INTERVAL: int = int(os.getenv("BTC_LOOP_INTERVAL", 3600))

    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_PATH: Path = Path(__file__).parent.parent / "logs" / "btc_bot.log"
    DB_PATH: Path = Path(__file__).parent.parent / "data" / "btc_trades.db"


btc_config = BtcConfig()
