from __future__ import annotations
import os
from pathlib import Path


class ScalpingConfig:
    EXCHANGE_ID: str = os.getenv("SCALP_EXCHANGE_ID", "bybit")
    API_KEY: str = os.getenv("BYBIT_API_KEY", "")
    API_SECRET: str = os.getenv("BYBIT_API_SECRET", "")
    SYMBOL: str = os.getenv("SCALP_SYMBOL", "BTC/USDT:USDT")

    PAPER_TRADING: bool = os.getenv("SCALP_PAPER_TRADING", "true").lower() == "true"
    PAPER_BALANCE: float = float(os.getenv("SCALP_PAPER_BALANCE", "10000"))

    LEVERAGE: int = int(os.getenv("SCALP_LEVERAGE", "5"))
    RISK_PCT: float = float(os.getenv("SCALP_RISK_PCT", "0.01"))

    TIMEFRAME: str = os.getenv("SCALP_TIMEFRAME", "5m")
    CANDLE_FETCH_COUNT: int = int(os.getenv("SCALP_CANDLE_FETCH_COUNT", "100"))

    ATR_PERIOD: int = int(os.getenv("SCALP_ATR_PERIOD", "14"))
    EMA_FAST: int = int(os.getenv("SCALP_EMA_FAST", "9"))
    EMA_SLOW: int = int(os.getenv("SCALP_EMA_SLOW", "21"))
    RSI_PERIOD: int = int(os.getenv("SCALP_RSI_PERIOD", "14"))
    SUPERTREND_PERIOD: int = int(os.getenv("SCALP_SUPERTREND_PERIOD", "10"))
    SUPERTREND_MULTIPLIER: float = float(os.getenv("SCALP_SUPERTREND_MULTIPLIER", "3.0"))
    VOLUME_MULTIPLIER: float = float(os.getenv("SCALP_VOLUME_MULTIPLIER", "1.2"))

    RSI_LONG_MIN: float = float(os.getenv("SCALP_RSI_LONG_MIN", "45"))
    RSI_LONG_MAX: float = float(os.getenv("SCALP_RSI_LONG_MAX", "65"))
    RSI_SHORT_MIN: float = float(os.getenv("SCALP_RSI_SHORT_MIN", "35"))
    RSI_SHORT_MAX: float = float(os.getenv("SCALP_RSI_SHORT_MAX", "55"))

    SL_ATR_MULT: float = float(os.getenv("SCALP_SL_ATR_MULT", "1.5"))
    TP1_ATR_MULT: float = float(os.getenv("SCALP_TP1_ATR_MULT", "1.0"))
    TP2_ATR_MULT: float = float(os.getenv("SCALP_TP2_ATR_MULT", "2.0"))

    SCAN_INTERVAL: int = int(os.getenv("SCALP_SCAN_INTERVAL", "30"))
    MANAGE_INTERVAL: int = int(os.getenv("SCALP_MANAGE_INTERVAL", "5"))

    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_PATH: Path = Path(__file__).parent.parent / "logs" / "scalp_bot.log"
    DB_PATH: Path = Path(__file__).parent.parent / "data" / "scalp_trades.db"


scalping_config = ScalpingConfig()
