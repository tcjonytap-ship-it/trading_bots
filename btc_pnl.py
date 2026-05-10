"""
P&L report for the BTC breakout bot.

Usage:
    python3 btc_pnl.py              # full report
    python3 btc_pnl.py --open       # open / active positions only
    python3 btc_pnl.py --closed     # closed trades only
    python3 btc_pnl.py --summary    # one-liner summary
"""
from __future__ import annotations
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import ccxt.async_support as ccxt
import btc.db as btc_db
from btc.config import btc_config
from btc.models import BtcPosition


# ── formatting ────────────────────────────────────────────────────────────────

W = 80
SEP  = "─" * W
DSEP = "═" * W

def header(title: str) -> str:
    pad = (W - len(title) - 2) // 2
    return f"{'═' * pad} {title} {'═' * (W - pad - len(title) - 2)}"

def usd(n: float) -> str:
    return f"{'+'if n >= 0 else ''}{n:.2f}"

def age(dt: datetime) -> str:
    delta = datetime.now(timezone.utc) - dt.replace(tzinfo=timezone.utc)
    s = int(delta.total_seconds())
    if s < 3600:  return f"{s // 60}m ago"
    if s < 86400: return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"


# ── live price ─────────────────────────────────────────────────────────────────

async def fetch_btc_price() -> float | None:
    exchange = getattr(ccxt, btc_config.EXCHANGE_ID)({"options": {"defaultType": "swap"}})
    try:
        ticker = await exchange.fetch_ticker(btc_config.SYMBOL)
        return float(ticker.get("last") or ticker.get("mark") or 0) or None
    except Exception:
        return None
    finally:
        await exchange.close()


# ── unrealized PnL ────────────────────────────────────────────────────────────

def unrealized_pnl(pos: BtcPosition, current_price: float) -> float:
    if pos.direction == "LONG":
        return (current_price - pos.entry_price) * pos.qty_remaining
    return (pos.entry_price - current_price) * pos.qty_remaining


# ── DB helpers ────────────────────────────────────────────────────────────────

def fetch_all_closed() -> list[BtcPosition]:
    import sqlite3
    path = btc_config.DB_PATH
    if not path.exists():
        return []
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM btc_positions WHERE state = 'CLOSED' ORDER BY closed_at DESC"
    ).fetchall()
    conn.close()
    from btc.db import _row_to_position
    return [_row_to_position(r) for r in rows]


# ── report sections ───────────────────────────────────────────────────────────

def section_summary(
    active: list[BtcPosition],
    closed: list[BtcPosition],
    current_price: float | None,
) -> list[str]:
    realized = sum(p.pnl_realized for p in closed)
    unreal = 0.0
    if current_price:
        for p in active:
            unreal += unrealized_pnl(p, current_price)
            unreal += p.pnl_realized  # partial closes already booked

    total = realized + unreal
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return [
        header(f"BTC BREAKOUT BOT  ·  {now}"),
        "",
        f"  {'Active positions:':<24}{len(active):>3}   "
        f"{'Paper mode:' if btc_config.PAPER_TRADING else 'LIVE mode:':<14}"
        f"{'YES' if btc_config.PAPER_TRADING else 'NO'}",
        f"  {'Closed trades:':<24}{len(closed):>3}   "
        f"Current BTC:   "
        f"{'$' + f'{current_price:,.2f}' if current_price else 'N/A'}",
        SEP,
        f"  {'Realized P&L:':<24}${realized:>10.2f}",
        f"  {'Unrealized P&L:':<24}${unreal:>10.2f}   (at current price)",
        f"  {'Total P&L:':<24}${total:>10.2f}",
        "",
    ]


def section_open(
    active: list[BtcPosition],
    current_price: float | None,
) -> list[str]:
    lines = [header("ACTIVE POSITIONS"), ""]
    if not active:
        lines += ["  (none)", ""]
        return lines

    lines += [
        f"  {'Dir':<6} {'Entry':>9} {'SL':>9} {'TP1':>9} {'TP2':>9} "
        f"{'Now':>9} {'Unreal.':>10} {'State':<12} {'Opened'}",
        "  " + SEP,
    ]

    for p in active:
        unreal = unrealized_pnl(p, current_price) if current_price else None
        running = (unreal + p.pnl_realized) if unreal is not None else None
        price_str   = f"{current_price:>9.2f}" if current_price else f"{'N/A':>9}"
        running_str = f"{'$'+usd(running):>10}" if running is not None else f"{'N/A':>10}"
        lines.append(
            f"  {p.direction:<6} {p.entry_price:>9.2f} {p.sl_price:>9.2f} "
            f"{p.tp1_price:>9.2f} {p.tp2_price:>9.2f} {price_str}  "
            f"{running_str} {p.state:<12} {age(p.opened_at)}"
        )

    lines.append("")
    return lines


def section_closed(closed: list[BtcPosition], limit: int = 20) -> list[str]:
    lines = [header(f"CLOSED TRADES  (last {min(limit, len(closed))})"), ""]
    if not closed:
        lines += ["  (none)", ""]
        return lines

    lines += [
        f"  {'Dir':<6} {'Entry':>9} {'Qty BTC':>10} {'PnL':>10} {'Closed'}",
        "  " + SEP,
    ]

    for p in closed[:limit]:
        closed_str = age(p.closed_at) if p.closed_at else "—"
        lines.append(
            f"  {p.direction:<6} "
            f"{p.entry_price:>9.2f} "
            f"{p.qty_btc:>10.4f} "
            f"{'$'+usd(p.pnl_realized):>10} "
            f"{closed_str}"
        )

    total = sum(p.pnl_realized for p in closed)
    profitable = sum(1 for p in closed if p.pnl_realized > 0)
    lines += [
        "  " + SEP,
        f"  {'Win rate:':<20}{profitable}/{len(closed)} "
        f"({profitable / len(closed) * 100:.0f}%)   "
        f"Total: ${usd(total)}",
        "",
    ]
    return lines


# ── main ──────────────────────────────────────────────────────────────────────

async def report(mode: str = "full") -> None:
    btc_db.init_db()
    active = [p for p in [btc_db.fetch_open_position()] if p is not None]
    closed = fetch_all_closed()

    current_price = await fetch_btc_price()

    if mode == "summary":
        realized = sum(p.pnl_realized for p in closed)
        unreal = sum(unrealized_pnl(p, current_price) + p.pnl_realized for p in active) \
            if current_price else 0.0
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        print(
            f"BTC PnL  ·  {now}  |  "
            f"Active: {len(active)}  Closed: {len(closed)}  "
            f"Realized: ${usd(realized)}  "
            f"Unrealized: {'$'+usd(unreal) if current_price else 'N/A'}  "
            f"BTC: {'$'+f'{current_price:,.2f}' if current_price else 'N/A'}"
        )
        return

    lines = ["", DSEP]
    lines += section_summary(active, closed, current_price)

    if mode in ("full", "open"):
        lines += section_open(active, current_price)
    if mode in ("full", "closed"):
        lines += section_closed(closed)

    lines += [DSEP, ""]
    print("\n".join(lines))


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--open" in args:
        mode = "open"
    elif "--closed" in args:
        mode = "closed"
    elif "--summary" in args:
        mode = "summary"
    else:
        mode = "full"

    asyncio.run(report(mode))
