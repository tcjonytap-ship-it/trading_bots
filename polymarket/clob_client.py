from __future__ import annotations
import asyncio
import httpx
from config import config
from polymarket.models import OrderBook
from strategy.signals.price_history import PriceCandle
from reporting.logger import logger

try:
    from py_clob_client.client import ClobClient as _ClobClient
    _SDK_AVAILABLE = True
except ImportError:
    _SDK_AVAILABLE = False
    logger.warning("py-clob-client not installed — falling back to httpx order book fetcher")


class ClobClient:
    def __init__(self) -> None:
        if _SDK_AVAILABLE:
            self._client = _ClobClient(host=config.CLOB_API_URL)
        else:
            self._client = None

    async def get_order_book(self, token_id: str) -> OrderBook | None:
        if _SDK_AVAILABLE:
            return await asyncio.to_thread(self._fetch_via_sdk, token_id)
        return await self._fetch_via_httpx(token_id)

    def _fetch_via_sdk(self, token_id: str) -> OrderBook | None:
        try:
            book = self._client.get_order_book(token_id)
            return self._parse_sdk_book(token_id, book)
        except Exception as exc:
            logger.debug(f"SDK order book error for {token_id}: {exc}")
            return None

    def _parse_sdk_book(self, token_id: str, book: object) -> OrderBook | None:
        try:
            bids = getattr(book, "bids", []) or []
            asks = getattr(book, "asks", []) or []

            best_bid = max((float(b.price) for b in bids), default=0.0)
            best_ask = min((float(a.price) for a in asks), default=0.0)

            bid_depth = sum(float(b.size) * float(b.price) for b in bids)
            ask_depth = sum(float(a.size) * float(a.price) for a in asks)

            return OrderBook(
                token_id=token_id,
                best_bid=best_bid,
                best_ask=best_ask,
                bid_depth=bid_depth,
                ask_depth=ask_depth,
            )
        except Exception as exc:
            logger.debug(f"Parse error for {token_id}: {exc}")
            return None

    async def _fetch_via_httpx(self, token_id: str) -> OrderBook | None:
        import httpx
        url = f"{config.CLOB_API_URL}/book"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(url, params={"token_id": token_id})
                resp.raise_for_status()
                data = resp.json()

            bids = data.get("bids", [])
            asks = data.get("asks", [])

            best_bid = max((float(b["price"]) for b in bids), default=0.0)
            best_ask = min((float(a["price"]) for a in asks), default=0.0)
            bid_depth = sum(float(b["size"]) * float(b["price"]) for b in bids)
            ask_depth = sum(float(a["size"]) * float(a["price"]) for a in asks)

            return OrderBook(
                token_id=token_id,
                best_bid=best_bid,
                best_ask=best_ask,
                bid_depth=bid_depth,
                ask_depth=ask_depth,
            )
        except Exception as exc:
            logger.debug(f"httpx order book error for {token_id}: {exc}")
            return None

    async def get_order_books_batch(
        self, token_ids: list[str]
    ) -> dict[str, OrderBook | None]:
        results: dict[str, OrderBook | None] = {}
        for i in range(0, len(token_ids), config.CLOB_BATCH_SIZE):
            batch = token_ids[i : i + config.CLOB_BATCH_SIZE]
            books = await asyncio.gather(
                *[self.get_order_book(tid) for tid in batch]
            )
            for tid, book in zip(batch, books):
                results[tid] = book
        return results

    async def get_price_history(
        self,
        token_id: str,
        interval: str = "6h",
        fidelity: int = 5,
    ) -> list[PriceCandle]:
        """
        Fetch CLOB price history candles.
        interval: "1h", "6h", "1d", "1w", "max"
        fidelity: candle width in minutes
        """
        url = f"{config.CLOB_API_URL}/prices-history"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    url,
                    params={"market": token_id, "interval": interval, "fidelity": fidelity},
                )
                resp.raise_for_status()
                history = resp.json().get("history", [])
            return [PriceCandle(timestamp=pt["t"], price=float(pt["p"])) for pt in history]
        except Exception as exc:
            logger.debug(f"Price history error for {token_id}: {exc}")
            return []

    async def get_last_trade_price(self, token_id: str) -> float | None:
        """Returns the price of the most recent matched trade, or None."""
        url = f"{config.CLOB_API_URL}/last-trade-price"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(url, params={"token_id": token_id})
                resp.raise_for_status()
                return float(resp.json()["price"])
        except Exception as exc:
            logger.debug(f"Last trade price error for {token_id}: {exc}")
            return None

    async def get_price_histories_batch(
        self, token_ids: list[str]
    ) -> dict[str, list[PriceCandle]]:
        results: dict[str, list[PriceCandle]] = {}
        for i in range(0, len(token_ids), config.CLOB_BATCH_SIZE):
            batch = token_ids[i : i + config.CLOB_BATCH_SIZE]
            histories = await asyncio.gather(
                *[self.get_price_history(tid) for tid in batch]
            )
            for tid, h in zip(batch, histories):
                results[tid] = h
        return results
