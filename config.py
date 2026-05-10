from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv(Path(__file__).parent / ".env")


class Config:
    GAMMA_API_URL: str = os.getenv("GAMMA_API_URL", "https://gamma-api.polymarket.com")
    CLOB_API_URL: str = os.getenv("CLOB_API_URL", "https://clob.polymarket.com")

    MIN_LIQUIDITY_USD: float = float(os.getenv("MIN_LIQUIDITY_USD", 10000))
    MIN_EDGE: float = float(os.getenv("MIN_EDGE", 0.05))
    DEFAULT_STAKE: float = float(os.getenv("DEFAULT_STAKE", 10.0))
    LOOP_INTERVAL_SECONDS: int = int(os.getenv("LOOP_INTERVAL_SECONDS", 300))
    MAX_OPEN_POSITIONS: int = int(os.getenv("MAX_OPEN_POSITIONS", 20))
    MARKETS_PAGE_SIZE: int = int(os.getenv("MARKETS_PAGE_SIZE", 50))
    CLOB_BATCH_SIZE: int = int(os.getenv("CLOB_BATCH_SIZE", 10))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    SLACK_WEBHOOK_URL: str | None = os.getenv("SLACK_WEBHOOK_URL")

    WHALE_TOP_N: int = int(os.getenv("WHALE_TOP_N", 20))
    WHALE_MIN_TRADE_USD: float = float(os.getenv("WHALE_MIN_TRADE_USD", 10.0))
    WHALE_DISCOVERY_HOURS: int = int(os.getenv("WHALE_DISCOVERY_HOURS", 24))

    DB_PATH: Path = Path(__file__).parent / "data" / "trades.db"
    LOG_PATH: Path = Path(__file__).parent / "logs" / "bot.log"


config = Config()
