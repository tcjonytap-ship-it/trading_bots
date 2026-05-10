"""
Polymarket Data API client.

Responsible for two things:
  1. Discovering top trader wallets from recent trade volume.
  2. Fetching open positions for those wallets, aggregated by market.
"""
from __future__ import annotations
import asyncio
from collections import defaultdict
import httpx
from reporting.logger import logger

DATA_API = "https://data-api.polymarket.com"
_UA = "Mozilla/5.0 (compatible; polymarket-bot/1.0)"


class DataClient:
    async def fetch_top_wallets(
        self,
        n: int,
        min_trade_usd: float = 10.0,
        sample_size: int = 500,
    ) -> list[str]:
        """
        Pull recent trades, rank unique wallets by total USD volume, return top N.
        Uses traded USD (size × price) as a proxy for whale activity.
        """
        try:
            async with httpx.AsyncClient(
                timeout=20, headers={"User-Agent": _UA}
            ) as client:
                resp = await client.get(
                    f"{DATA_API}/trades", params={"limit": sample_size}
                )
                resp.raise_for_status()
                trades: list[dict] = resp.json()
        except Exception as exc:
            logger.warning(f"DataClient: trade fetch failed: {exc}")
            return []

        volume: dict[str, float] = defaultdict(float)
        for t in trades:
            wallet = t.get("proxyWallet", "")
            if not wallet:
                continue
            usd = float(t.get("size", 0)) * float(t.get("price", 0))
            if usd < min_trade_usd:
                continue
            volume[wallet] += usd

        top = sorted(volume, key=lambda w: volume[w], reverse=True)[:n]
        logger.info(f"DataClient: {len(top)} whale wallets discovered (sample={sample_size})")
        return top

    async def fetch_whale_positions(
        self, wallets: list[str]
    ) -> dict[str, dict[str, float]]:
        """
        Fetch open positions for all wallets concurrently.

        Returns:
          {condition_id: {token_id: cumulative_current_value_usd}}

        token_id matches MarketSummary.yes_token_id / no_token_id so callers
        can distinguish YES vs NO without parsing outcome strings.
        """
        if not wallets:
            return {}

        async with httpx.AsyncClient(
            timeout=20, headers={"User-Agent": _UA}
        ) as client:
            raw_results = await asyncio.gather(
                *[self._fetch_positions(client, w) for w in wallets],
                return_exceptions=True,
            )

        merged: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for result in raw_results:
            if isinstance(result, Exception) or not result:
                continue
            for pos in result:
                cid = pos.get("conditionId", "")
                asset = pos.get("asset", "")
                val = float(pos.get("currentValue") or 0)
                if cid and asset and val > 0:
                    merged[cid][asset] += val

        return {cid: dict(tokens) for cid, tokens in merged.items()}

    async def _fetch_positions(
        self, client: httpx.AsyncClient, wallet: str
    ) -> list[dict] | None:
        try:
            resp = await client.get(
                f"{DATA_API}/positions", params={"user": wallet}
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            logger.debug(f"DataClient: positions failed for {wallet[:10]}…: {exc}")
            return None
