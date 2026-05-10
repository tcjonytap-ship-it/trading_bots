from __future__ import annotations
import asyncio
import httpx
from loguru import logger
from scalping.config import scalping_config

_BASE_URL = "https://api.telegram.org/bot{token}/sendMessage"


async def _send(text: str) -> None:
    token = scalping_config.TELEGRAM_BOT_TOKEN
    chat_id = scalping_config.TELEGRAM_CHAT_ID
    if not token or not chat_id:
        return
    url = _BASE_URL.format(token=token)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
            )
            if resp.status_code != 200:
                logger.warning(f"[SCALP][TG] {resp.status_code}: {resp.text[:120]}")
    except Exception as exc:
        logger.warning(f"[SCALP][TG] sendMessage failed: {exc}")


def notify(text: str) -> None:
    """
    Schedule a Telegram notification as a fire-and-forget asyncio task.
    Never raises, never blocks the trading loop.
    """
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_send(text), name="tg-notify")
    except RuntimeError:
        pass
