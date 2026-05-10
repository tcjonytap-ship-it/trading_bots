from __future__ import annotations
import json
import httpx
from typing import AsyncIterator
from config import config
from polymarket.models import MarketSummary
from reporting.logger import logger


class GammaClient:
    def __init__(self) -> None:
        self._base = config.GAMMA_API_URL.rstrip("/")

    async def get_active_markets(
        self,
        min_liquidity: float | None = None,
    ) -> list[MarketSummary]:
        min_liq = min_liquidity if min_liquidity is not None else config.MIN_LIQUIDITY_USD
        markets: list[MarketSummary] = []
        offset = 0

        async with httpx.AsyncClient(timeout=30) as client:
            while True:
                params = {
                    "active": "true",
                    "closed": "false",
                    "archived": "false",
                    "enableOrderBook": "true",
                    "limit": config.MARKETS_PAGE_SIZE,
                    "offset": offset,
                }
                try:
                    resp = await client.get(f"{self._base}/markets", params=params)
                    resp.raise_for_status()
                    page: list[dict] = resp.json()
                except httpx.HTTPError as exc:
                    logger.error(f"Gamma API error: {exc}")
                    break

                if not page:
                    break

                for raw in page:
                    market = self._parse(raw)
                    if market is None:
                        continue
                    if market.liquidity < min_liq:
                        continue
                    markets.append(market)

                if len(page) < config.MARKETS_PAGE_SIZE:
                    break
                offset += config.MARKETS_PAGE_SIZE

        logger.info(f"Fetched {len(markets)} active markets above ${min_liq:,.0f} liquidity")
        return markets

    def _parse(self, raw: dict) -> MarketSummary | None:
        try:
            tokens = raw.get("clobTokenIds") or raw.get("tokens", [])
            if isinstance(tokens, str):
                tokens = json.loads(tokens)

            if len(tokens) < 2:
                return None

            outcomes = raw.get("outcomes", "[]")
            if isinstance(outcomes, str):
                outcomes = json.loads(outcomes)

            outcome_prices = raw.get("outcomePrices", "[]")
            if isinstance(outcome_prices, str):
                outcome_prices = json.loads(outcome_prices)

            # outcomes[0] is typically "Yes", outcomes[1] "No"
            yes_idx = 0
            no_idx = 1
            if outcomes and outcomes[0].lower().startswith("no"):
                yes_idx, no_idx = 1, 0

            yes_price = float(outcome_prices[yes_idx]) if outcome_prices else 0.5
            no_price = float(outcome_prices[no_idx]) if outcome_prices else 0.5

            return MarketSummary(
                condition_id=raw["conditionId"],
                gamma_id=str(raw["id"]) if raw.get("id") is not None else None,
                question=raw.get("question", ""),
                yes_token_id=tokens[yes_idx],
                no_token_id=tokens[no_idx],
                yes_price=yes_price,
                no_price=no_price,
                liquidity=float(raw.get("liquidity", 0) or 0),
                volume=float(raw.get("volume", 0) or 0),
                end_date_iso=raw.get("endDateIso"),
                accepting_orders=bool(raw.get("acceptingOrders", True)),
            )
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            logger.debug(f"Skipping malformed market: {exc}")
            return None
