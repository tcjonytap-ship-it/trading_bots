"""
P&L report for the BTC scalping bot.

Usage:
    python3 scalp_pnl.py              # full closed-trade report
    python3 scalp_pnl.py --open       # show open/half-closed position
    python3 scalp_pnl.py --closed     # closed trades table
    python3 scalp_pnl.py --summary    # summary stats + win rate
"""
from __future__ import annotations
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import scalping.db as scalp_db
from scalping.config import scalping_config
from scalping.models import ScalpPosition
from btc.exchange import ExchangeClient


def _fmt_dt(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%Y-%m-%d %H:%M")


def _print_summary(summary: dict, current_price: float | None) -> None:
    closed = summary["closed_count"] or 0
    wins = summary["wins"] or 0
    total_pnl = summary["total_pnl"] or 0.0
    win_rate = (wins / closed * 100) if closed > 0 else 0.0
    target = "✅" if win_rate >= 60 else "⚠️ "

    print("\n╔══════════════════════════════════════╗")
    print("║      SCALPING BOT — PnL SUMMARY      ║")
    print("╚══════════════════════════════════════╝")
    print(f"  Open positions   : {summary['open_count']}")
    print(f"  Half-closed      : {summary['half_closed_count']}")
    print(f"  Closed trades    : {closed}")
    print(f"  Wins             : {wins}")
    print(f"  Win rate         : {target} {win_rate:.1f}%  (target: ≥60%)")
    print(f"  Total PnL        : ${total_pnl:+.2f}")
    if current_price:
        print(f"  BTC price (live) : ${current_price:,.2f}")
    print()


def _print_closed_table(positions: list[ScalpPosition]) -> None:
    if not positions:
        print("  No closed trades yet.\n")
        return
    header = f"  {'#':>4}  {'Dir':6}  {'Entry':>10}  {'Exit PnL':>10}  {'Total PnL':>10}  {'Reason':8}  {'Opened'}"
    print(header)
    print("  " + "─" * (len(header) - 2))
    for pos in positions:
        print(
            f"  {pos.id:>4}  {pos.direction:<6}  "
            f"${pos.entry_price:>9,.2f}  "
            f"${pos.pnl_realized:>+9.2f}  "
            f"${pos.pnl_realized:>+9.2f}  "
            f"{(pos.close_reason or '—'):<8}  "
            f"{_fmt_dt(pos.opened_at)}"
        )
    print()


def _print_open(current_price: float | None) -> None:
    pos = scalp_db.fetch_open_position()
    if pos is None:
        print("  No open position.\n")
        return

    unrealized = 0.0
    if current_price:
        if pos.direction == "LONG":
            unrealized = (current_price - pos.entry_price) * pos.qty_remaining
        else:
            unrealized = (pos.entry_price - current_price) * pos.qty_remaining

    print(f"\n  Open position (id={pos.id})")
    print(f"  Direction  : {pos.direction}")
    print(f"  State      : {pos.state}")
    print(f"  Entry      : ${pos.entry_price:,.2f}")
    print(f"  Qty total  : {pos.qty_btc:.6f} BTC")
    print(f"  Qty remain : {pos.qty_remaining:.6f} BTC")
    print(f"  SL         : ${pos.sl_price:,.2f}")
    print(f"  TP1        : ${pos.tp1_price:,.2f}")
    print(f"  TP2        : ${pos.tp2_price:,.2f}")
    print(f"  ATR @ open : {pos.atr:.2f}")
    print(f"  Realized   : ${pos.pnl_realized:+.2f}")
    if current_price:
        print(f"  Unrealized : ${unrealized:+.2f}  (price=${current_price:,.2f})")
    print(f"  Opened     : {_fmt_dt(pos.opened_at)}")
    print()


async def _get_price() -> float | None:
    try:
        async with ExchangeClient(scalping_config) as ex:
            return await ex.get_current_price()
    except Exception:
        return None


def main() -> None:
    args = set(sys.argv[1:])
    show_open = "--open" in args
    show_closed = "--closed" in args
    show_summary = "--summary" in args
    show_all = not (show_open or show_closed or show_summary)

    scalp_db.init_db()
    current_price = asyncio.run(_get_price())
    summary = scalp_db.get_summary()

    if show_summary or show_all:
        _print_summary(summary, current_price)

    if show_open or show_all:
        print("── Open Position ──────────────────────────")
        _print_open(current_price)

    if show_closed or show_all:
        print("── Closed Trades ──────────────────────────")
        _print_closed_table(scalp_db.fetch_closed_positions())


if __name__ == "__main__":
    main()
