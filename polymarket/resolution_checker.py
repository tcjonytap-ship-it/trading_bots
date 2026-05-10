from __future__ import annotations
import asyncio
import json
import httpx
from config import config
from polymarket.models import SimulatedTrade
from storage import db
from reporting.logger import logger

RESOLUTION_THRESHOLD = 0.99   # price at which we consider an outcome "won"
CANCELLED_THRESHOLD  = 0.01   # both prices below this → market invalid/cancelled


class ResolutionChecker:
    def __init__(self) -> None:
        self._base = config.GAMMA_API_URL.rstrip("/")

    async def check_and_resolve(self, trader) -> int:
        """
        Check all open paper trades for resolution. Returns count of resolved trades.
        Calls trader.resolve() for each settled market.
        """
        open_trades = db.fetch_open_trades()
        if not open_trades:
            return 0

        resolvable = [t for t in open_trades if t.gamma_id]
        if not resolvable:
            logger.debug("No open trades with gamma_id — skipping resolution check")
            return 0

        logger.debug(f"Checking resolution for {len(resolvable)} open positions")

        results = await asyncio.gather(
            *[self._fetch_outcome(t) for t in resolvable],
            return_exceptions=True,
        )

        resolved = 0
        for trade, result in zip(resolvable, results):
            if isinstance(result, Exception):
                logger.debug(f"Resolution fetch error [{trade.gamma_id}]: {result}")
                continue
            if result is None:
                continue   # not yet resolved

            yes_won, cancelled = result
            if cancelled:
                db.update_trade_status(trade.id, "cancelled", 0.0)
                trader._open_condition_ids.discard(trade.condition_id)
                logger.info(
                    f"[CANCELLED] {trade.question[:60]} | "
                    f"market was voided — stake returned"
                )
            else:
                trader.resolve(trade.condition_id, yes_won)
            resolved += 1

        return resolved

    async def _fetch_outcome(
        self, trade: SimulatedTrade
    ) -> tuple[bool, bool] | None:
        """
        Fetch the current outcome for a market.
        Returns (yes_won: bool, cancelled: bool) if resolved, None if still open.
        """
        url = f"{self._base}/markets/{trade.gamma_id}"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"HTTP error: {exc}") from exc

        if not data.get("closed", False):
            return None

        outcomes_raw = data.get("outcomes", "[]")
        prices_raw = data.get("outcomePrices", "[]")

        outcomes: list[str] = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw
        prices: list[float] = [
            float(p)
            for p in (json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw)
        ]

        if not prices:
            return None

        max_price = max(prices)

        if max_price < CANCELLED_THRESHOLD:
            return (False, True)   # cancelled — no winner

        if max_price < RESOLUTION_THRESHOLD:
            return None   # closed but not yet fully settled (e.g. UMA in-dispute)

        winning_idx = prices.index(max_price)
        winning_outcome = outcomes[winning_idx].lower() if winning_idx < len(outcomes) else ""
        yes_won = "yes" in winning_outcome or (
            # fallback: if no outcome name, assume index 0 = YES
            "no" not in winning_outcome and winning_idx == 0
        )
        return (yes_won, False)
