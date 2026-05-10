from __future__ import annotations
import asyncio
import uuid
from typing import TYPE_CHECKING
import ccxt.async_support as ccxt
from loguru import logger
from btc.config import btc_config
from btc.models import Candle

if TYPE_CHECKING:
    from types import TracebackType


class ExchangeClient:
    def __init__(self, config: type = btc_config) -> None:
        self._config = config
        self._exchange: ccxt.Exchange = getattr(ccxt, config.EXCHANGE_ID)({
            "apiKey": config.API_KEY,
            "secret": config.API_SECRET,
            "options": {"defaultType": "swap"},
        })
        self._paper_balance: float = config.PAPER_BALANCE

    async def __aenter__(self) -> "ExchangeClient":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: "TracebackType | None",
    ) -> None:
        await self._exchange.close()

    async def setup(self) -> None:
        if not self._config.PAPER_TRADING:
            try:
                await self._exchange.set_leverage(
                    self._config.LEVERAGE,
                    self._config.SYMBOL,
                    params={"marginMode": "isolated"},
                )
            except (ccxt.ExchangeError, ccxt.NetworkError) as exc:
                logger.warning(f"[BTC] set_leverage failed (non-fatal): {exc}")
        logger.info(
            f"[BTC] Exchange ready | exchange={self._config.EXCHANGE_ID} | "
            f"symbol={self._config.SYMBOL} | leverage={self._config.LEVERAGE}x | "
            f"paper={self._config.PAPER_TRADING}"
        )

    async def get_balance_usdt(self) -> float:
        if self._config.PAPER_TRADING:
            return self._paper_balance
        try:
            balance = await self._exchange.fetch_balance()
            return float(balance.get("USDT", {}).get("free", 0.0))
        except ccxt.AuthenticationError:
            logger.critical("[BTC] Authentication error fetching balance")
            raise
        except ccxt.RateLimitExceeded:
            logger.warning("[BTC] Rate limit hit fetching balance — sleeping 60s")
            await asyncio.sleep(60)
            return 0.0
        except (ccxt.NetworkError, ccxt.ExchangeError) as exc:
            logger.warning(f"[BTC] get_balance_usdt error: {exc}")
            return 0.0

    async def get_ohlcv(self, limit: int) -> list[Candle]:
        try:
            raw = await self._exchange.fetch_ohlcv(
                self._config.SYMBOL,
                timeframe=self._config.TIMEFRAME,
                limit=limit,
            )
            return [
                Candle(
                    timestamp=int(row[0]),
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                )
                for row in raw
            ]
        except ccxt.RateLimitExceeded:
            logger.warning("[BTC] Rate limit hit fetching OHLCV — sleeping 60s")
            await asyncio.sleep(60)
            return []
        except (ccxt.NetworkError, ccxt.ExchangeError) as exc:
            logger.warning(f"[BTC] get_ohlcv error: {exc}")
            return []
        except Exception as exc:
            logger.exception(f"[BTC] Unexpected error in get_ohlcv: {exc}")
            return []

    async def get_current_price(self) -> float | None:
        try:
            ticker = await self._exchange.fetch_ticker(self._config.SYMBOL)
            price = ticker.get("last") or ticker.get("mark")
            return float(price) if price is not None else None
        except ccxt.RateLimitExceeded:
            logger.warning("[BTC] Rate limit hit fetching price — sleeping 60s")
            await asyncio.sleep(60)
            return None
        except (ccxt.NetworkError, ccxt.ExchangeError) as exc:
            logger.warning(f"[BTC] get_current_price error: {exc}")
            return None
        except Exception as exc:
            logger.exception(f"[BTC] Unexpected error in get_current_price: {exc}")
            return None

    async def open_position(
        self,
        direction: str,
        qty_btc: float,
    ) -> str | None:
        side = "buy" if direction == "LONG" else "sell"
        if self._config.PAPER_TRADING:
            order_id = f"PAPER-{uuid.uuid4()}"
            price = await self.get_current_price()
            logger.info(
                f"[BTC][PAPER] open_position | {direction} | qty={qty_btc:.6f} BTC | "
                f"simulated_fill={price} | order_id={order_id}"
            )
            return order_id
        try:
            order = await self._exchange.create_order(
                self._config.SYMBOL,
                "market",
                side,
                qty_btc,
            )
            return str(order.get("id", ""))
        except ccxt.AuthenticationError:
            logger.critical("[BTC] Authentication error opening position")
            raise
        except ccxt.InsufficientFunds as exc:
            logger.error(f"[BTC] Insufficient funds: {exc}")
            return None
        except ccxt.RateLimitExceeded:
            logger.warning("[BTC] Rate limit hit opening position — sleeping 60s")
            await asyncio.sleep(60)
            return None
        except (ccxt.NetworkError, ccxt.ExchangeError) as exc:
            logger.warning(f"[BTC] open_position error: {exc}")
            return None
        except Exception as exc:
            logger.exception(f"[BTC] Unexpected error in open_position: {exc}")
            return None

    async def close_partial(
        self,
        direction: str,
        qty_btc: float,
        reason: str = "",
    ) -> str | None:
        # Close order is the opposite side
        close_side = "sell" if direction == "LONG" else "buy"
        if self._config.PAPER_TRADING:
            order_id = f"PAPER-{uuid.uuid4()}"
            price = await self.get_current_price()
            logger.info(
                f"[BTC][PAPER] close_partial | {direction} | qty={qty_btc:.6f} BTC | "
                f"reason={reason} | simulated_fill={price} | order_id={order_id}"
            )
            return order_id
        try:
            order = await self._exchange.create_order(
                self._config.SYMBOL,
                "market",
                close_side,
                qty_btc,
                params={"reduceOnly": True},
            )
            return str(order.get("id", ""))
        except ccxt.AuthenticationError:
            logger.critical("[BTC] Authentication error closing position")
            raise
        except ccxt.RateLimitExceeded:
            logger.warning("[BTC] Rate limit hit closing position — sleeping 60s")
            await asyncio.sleep(60)
            return None
        except (ccxt.NetworkError, ccxt.ExchangeError) as exc:
            logger.warning(f"[BTC] close_partial error ({reason}): {exc}")
            return None
        except Exception as exc:
            logger.exception(f"[BTC] Unexpected error in close_partial ({reason}): {exc}")
            return None
