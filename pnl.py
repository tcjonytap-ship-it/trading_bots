"""
P&L report for the Polymarket paper-trading bot.

Usage:
    python3 pnl.py                       # full report to terminal
    python3 pnl.py --open                # open positions only
    python3 pnl.py --closed              # closed trades only
    python3 pnl.py --summary             # one-liner summary
    python3 pnl.py --notify              # send full report to Slack
    python3 pnl.py --summary --notify    # send one-liner to Slack
"""
from __future__ import annotations
import asyncio
import os
import sys
import json
from datetime import datetime, timezone

import httpx

from config import config
from storage import db


# ── formatting helpers ────────────────────────────────────────────────────────

W = 80
SEP   = "─" * W
DSEP  = "═" * W
BLANK = ""

def header(title: str) -> str:
    pad = (W - len(title) - 2) // 2
    return f"{'═' * pad} {title} {'═' * (W - pad - len(title) - 2)}"

def row(*cols: str, widths: list[int]) -> str:
    parts = []
    for i, (col, w) in enumerate(zip(cols, widths)):
        align = ">" if i > 0 else "<"
        parts.append(f"{col:{align}{w}}")
    return "  ".join(parts)

def pct(n: float) -> str:
    return f"{n * 100:+.1f}%"

def usd(n: float) -> str:
    sign = "+" if n >= 0 else ""
    return f"{sign}${n:.2f}"

def prob(p: float) -> str:
    return f"{p:.3f}"

def age(dt: datetime) -> str:
    delta = datetime.now(timezone.utc) - dt.replace(tzinfo=timezone.utc)
    s = int(delta.total_seconds())
    if s < 3600:   return f"{s // 60}m ago"
    if s < 86400:  return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"


# ── live price fetch ──────────────────────────────────────────────────────────

async def fetch_current_prices(
    condition_ids: list[str],
) -> dict[str, tuple[float, float]]:
    """Return {condition_id: (yes_price, no_price)} for open positions."""
    if not condition_ids:
        return {}

    result: dict[str, tuple[float, float]] = {}
    base = config.GAMMA_API_URL.rstrip("/")

    async with httpx.AsyncClient(timeout=20) as client:
        for i in range(0, len(condition_ids), 20):
            batch = condition_ids[i : i + 20]
            try:
                resp = await client.get(
                    f"{base}/markets",
                    params={"active": "true", "closed": "false", "limit": 100},
                )
                resp.raise_for_status()
                markets = resp.json()
                for m in markets:
                    cid = m.get("conditionId")
                    if cid not in batch:
                        continue
                    prices_raw   = m.get("outcomePrices", "[]")
                    outcomes_raw = m.get("outcomes", "[]")
                    prices   = [float(p) for p in (json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw)]
                    outcomes = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw
                    if len(prices) < 2:
                        continue
                    yes_idx = 0
                    if outcomes and outcomes[0].lower().startswith("no"):
                        yes_idx = 1
                    result[cid] = (prices[yes_idx], prices[1 - yes_idx])
            except Exception:
                pass

    return result


# ── Slack notification ────────────────────────────────────────────────────────

async def send_slack_notification(text: str) -> None:
    webhook_url = os.getenv("SLACK_WEBHOOK_URL") or config.__class__.__dict__.get("SLACK_WEBHOOK_URL")
    if not webhook_url:
        webhook_url = getattr(config, "SLACK_WEBHOOK_URL", None)
    if not webhook_url:
        print("Error: SLACK_WEBHOOK_URL not set in .env", file=sys.stderr)
        sys.exit(1)

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            webhook_url,
            json={"text": f"```\n{text}\n```"},
        )
        if resp.status_code != 200:
            print(f"Slack error {resp.status_code}: {resp.text}", file=sys.stderr)
            sys.exit(1)


# ── report sections ───────────────────────────────────────────────────────────

def section_summary(
    open_trades,
    closed_trades,
    current_prices: dict,
) -> list[str]:
    won       = [t for t in closed_trades if t.status == "won"]
    lost      = [t for t in closed_trades if t.status == "lost"]
    cancelled = [t for t in closed_trades if t.status == "cancelled"]

    realized = sum(t.pnl for t in closed_trades if t.pnl is not None)
    win_rate = len(won) / max(len(won) + len(lost), 1)

    unrealized = 0.0
    for t in open_trades:
        prices = current_prices.get(t.condition_id)
        if prices:
            curr = prices[0] if t.side == "BUY_YES" else prices[1]
            unrealized += t.shares * (curr - t.fill_price)

    exposure  = sum(t.stake for t in open_trades)
    total_pnl = realized + unrealized

    return [
        header("PORTFOLIO SUMMARY"),
        BLANK,
        f"  {'Open positions:':<22}{len(open_trades):>4}   Exposure:     ${exposure:>8.2f}",
        f"  {'Closed trades:':<22}{len(closed_trades):>4}   "
        f"Won: {len(won)}  Lost: {len(lost)}  Cancelled: {len(cancelled)}",
        SEP,
        f"  {'Realized P&L:':<22}{usd(realized):>10}   Win rate:  {win_rate * 100:.1f}%",
        f"  {'Unrealized P&L:':<22}{usd(unrealized):>10}   (at current market prices)",
        f"  {'Total P&L:':<22}{usd(total_pnl):>10}",
        BLANK,
    ]


def section_open(open_trades, current_prices: dict) -> list[str]:
    if not open_trades:
        return [header("OPEN POSITIONS"), BLANK, "  (none)", BLANK]

    W_Q, W_SIDE, W_FILL, W_STAKE, W_CURR, W_PNL, W_AGE = 38, 5, 6, 7, 6, 9, 8
    lines = [
        header("OPEN POSITIONS"),
        BLANK,
        "  " + row("Market", "Side", "Fill", "Stake", "Now", "Unreal.", "Opened",
                   widths=[W_Q, W_SIDE, W_FILL, W_STAKE, W_CURR, W_PNL, W_AGE]),
        "  " + row(*["─" * w for w in [W_Q, W_SIDE, W_FILL, W_STAKE, W_CURR, W_PNL, W_AGE]],
                   widths=[W_Q, W_SIDE, W_FILL, W_STAKE, W_CURR, W_PNL, W_AGE]),
    ]

    for t in sorted(open_trades, key=lambda x: x.opened_at, reverse=True):
        prices     = current_prices.get(t.condition_id)
        curr_price = None
        unreal     = None
        if prices:
            curr_price = prices[0] if t.side == "BUY_YES" else prices[1]
            unreal = t.shares * (curr_price - t.fill_price)

        lines.append(
            "  " + row(
                t.question[:W_Q],
                "YES" if t.side == "BUY_YES" else "NO",
                prob(t.fill_price),
                f"${t.stake:.1f}",
                prob(curr_price) if curr_price is not None else "  N/A",
                usd(unreal) if unreal is not None else "    N/A",
                age(t.opened_at),
                widths=[W_Q, W_SIDE, W_FILL, W_STAKE, W_CURR, W_PNL, W_AGE],
            )
        )

    lines.append(BLANK)
    return lines


def section_closed(closed_trades, limit: int = 20) -> list[str]:
    if not closed_trades:
        return [header("CLOSED TRADES"), BLANK, "  (none)", BLANK]

    recent = sorted(closed_trades, key=lambda t: t.closed_at or t.opened_at, reverse=True)[:limit]
    W_Q, W_SIDE, W_FILL, W_STATUS, W_PNL, W_EDGE, W_WHEN = 38, 5, 6, 6, 9, 7, 9

    lines = [
        header(f"CLOSED TRADES  (last {min(limit, len(closed_trades))})"),
        BLANK,
        "  " + row("Market", "Side", "Fill", "Result", "P&L", "Edge", "Closed",
                   widths=[W_Q, W_SIDE, W_FILL, W_STATUS, W_PNL, W_EDGE, W_WHEN]),
        "  " + row(*["─" * w for w in [W_Q, W_SIDE, W_FILL, W_STATUS, W_PNL, W_EDGE, W_WHEN]],
                   widths=[W_Q, W_SIDE, W_FILL, W_STATUS, W_PNL, W_EDGE, W_WHEN]),
    ]

    for t in recent:
        lines.append(
            "  " + row(
                t.question[:W_Q],
                "YES" if t.side == "BUY_YES" else "NO",
                prob(t.fill_price),
                {"won": "WON ✓", "lost": "LOST ✗", "cancelled": "VOID"}.get(t.status, t.status),
                usd(t.pnl) if t.pnl is not None else "    N/A",
                pct(t.edge),
                age(t.closed_at) if t.closed_at else "—",
                widths=[W_Q, W_SIDE, W_FILL, W_STATUS, W_PNL, W_EDGE, W_WHEN],
            )
        )

    lines.append(BLANK)
    return lines


def section_model(all_trades) -> list[str]:
    closed = [t for t in all_trades if t.status in ("won", "lost")]
    if not closed:
        return []

    won  = [t for t in closed if t.status == "won"]
    lost = [t for t in closed if t.status == "lost"]

    avg_edge      = sum(t.edge for t in closed) / len(closed)
    avg_edge_won  = sum(t.edge for t in won) / max(len(won), 1)
    avg_edge_lost = sum(t.edge for t in lost) / max(len(lost), 1)

    high_edge = [t for t in closed if t.edge >= 0.08]
    low_edge  = [t for t in closed if t.edge  < 0.08]
    he_wr = sum(1 for t in high_edge if t.status == "won") / max(len(high_edge), 1)
    le_wr = sum(1 for t in low_edge  if t.status == "won") / max(len(low_edge),  1)

    total_staked = sum(t.stake for t in closed)
    total_pnl    = sum(t.pnl for t in closed if t.pnl is not None)
    roi          = total_pnl / total_staked if total_staked > 0 else 0

    return [
        header("MODEL PERFORMANCE"),
        BLANK,
        f"  {'Avg edge at entry:':<30}{pct(avg_edge):>8}",
        f"  {'Avg edge on winners:':<30}{pct(avg_edge_won):>8}",
        f"  {'Avg edge on losers:':<30}{pct(avg_edge_lost):>8}",
        SEP,
        f"  {'High-edge (≥8¢) win rate:':<30}{he_wr * 100:>7.1f}%  ({len(high_edge)} trades)",
        f"  {'Low-edge  (<8¢) win rate:':<30}{le_wr * 100:>7.1f}%  ({len(low_edge)} trades)",
        SEP,
        f"  {'Total staked:':<30}{'$' + f'{total_staked:.2f}':>8}",
        f"  {'Return on staked capital:':<30}{pct(roi):>8}",
        BLANK,
    ]


# ── main ──────────────────────────────────────────────────────────────────────

def _fetch_closed_trades():
    from storage.db import _conn, _row_to_trade
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status != 'open' ORDER BY closed_at DESC"
        ).fetchall()
    return [_row_to_trade(r) for r in rows]


async def report(mode: str = "full", notify: bool = False) -> None:
    db.init_db()
    open_trades   = db.fetch_open_trades()
    closed_trades = _fetch_closed_trades()
    all_trades    = open_trades + closed_trades

    current_prices: dict = {}
    if open_trades:
        current_prices = await fetch_current_prices([t.condition_id for t in open_trades])

    if mode == "summary":
        won       = [t for t in closed_trades if t.status == "won"]
        lost      = [t for t in closed_trades if t.status == "lost"]
        realized  = sum(t.pnl for t in closed_trades if t.pnl is not None)
        unrealized = sum(
            t.shares * (
                current_prices.get(t.condition_id, (t.fill_price, t.fill_price))[
                    0 if t.side == "BUY_YES" else 1
                ] - t.fill_price
            )
            for t in open_trades
        )
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        text = (
            f"📊 Polymarket PnL  ·  {now_str}\n"
            f"Open: {len(open_trades)}  Won: {len(won)}  Lost: {len(lost)}  "
            f"Realized: {usd(realized)}  Unrealized: {usd(unrealized)}  "
            f"Total: {usd(realized + unrealized)}"
        )
        print(text)
        if notify:
            await send_slack_notification(text)
        return

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = [BLANK, DSEP, header(f"POLYMARKET PAPER TRADING  ·  {now_str}"), DSEP, BLANK]
    lines += section_summary(open_trades, closed_trades, current_prices)
    if mode in ("full", "open"):
        lines += section_open(open_trades, current_prices)
    if mode in ("full", "closed"):
        lines += section_closed(closed_trades)
    if mode == "full":
        lines += section_model(all_trades)
    lines += [DSEP, BLANK]

    output = "\n".join(lines)
    print(output)
    if notify:
        await send_slack_notification(output)


if __name__ == "__main__":
    args   = sys.argv[1:]
    notify = "--notify" in args

    if "--open" in args:
        mode = "open"
    elif "--closed" in args:
        mode = "closed"
    elif "--summary" in args:
        mode = "summary"
    else:
        mode = "full"

    asyncio.run(report(mode, notify=notify))
