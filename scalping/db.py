from __future__ import annotations
import sqlite3
from datetime import datetime
from scalping.config import scalping_config
from scalping.models import ScalpPosition

_DB_PATH = scalping_config.DB_PATH


def _conn() -> sqlite3.Connection:
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS scalp_positions (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            direction         TEXT NOT NULL,
            entry_price       REAL NOT NULL,
            qty_btc           REAL NOT NULL,
            qty_remaining     REAL NOT NULL,
            sl_price          REAL NOT NULL,
            tp1_price         REAL NOT NULL,
            tp2_price         REAL NOT NULL,
            sl_distance       REAL NOT NULL,
            atr               REAL NOT NULL,
            notional_usd      REAL NOT NULL,
            risk_usd          REAL NOT NULL,
            state             TEXT NOT NULL DEFAULT 'OPEN',
            pnl_realized      REAL NOT NULL DEFAULT 0.0,
            candle_ts         INTEGER NOT NULL DEFAULT 0,
            close_reason      TEXT,
            exchange_order_id TEXT,
            opened_at         TEXT NOT NULL,
            closed_at         TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_scalp_state ON scalp_positions(state);
        """)


def insert_position(pos: ScalpPosition) -> int:
    with _conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO scalp_positions
                (direction, entry_price, qty_btc, qty_remaining, sl_price,
                 tp1_price, tp2_price, sl_distance, atr, notional_usd, risk_usd,
                 state, pnl_realized, candle_ts, close_reason, exchange_order_id,
                 opened_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pos.direction, pos.entry_price, pos.qty_btc, pos.qty_remaining,
                pos.sl_price, pos.tp1_price, pos.tp2_price, pos.sl_distance,
                pos.atr, pos.notional_usd, pos.risk_usd,
                pos.state, pos.pnl_realized, pos.candle_ts, pos.close_reason,
                pos.exchange_order_id, pos.opened_at.isoformat(), None,
            ),
        )
        return cursor.lastrowid


def fetch_open_position() -> ScalpPosition | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM scalp_positions WHERE state != 'CLOSED' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return _row_to_position(row) if row else None


def update_position(pos: ScalpPosition) -> None:
    with _conn() as conn:
        conn.execute(
            """
            UPDATE scalp_positions
            SET qty_remaining = ?, sl_price = ?, state = ?, pnl_realized = ?
            WHERE id = ?
            """,
            (pos.qty_remaining, pos.sl_price, pos.state, pos.pnl_realized, pos.id),
        )


def close_position(pos: ScalpPosition) -> None:
    with _conn() as conn:
        conn.execute(
            """
            UPDATE scalp_positions
            SET state = 'CLOSED', pnl_realized = ?, closed_at = ?, close_reason = ?
            WHERE id = ?
            """,
            (pos.pnl_realized, pos.closed_at.isoformat(), pos.close_reason, pos.id),
        )


def get_summary() -> dict:
    with _conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE state = 'OPEN')        AS open_count,
                COUNT(*) FILTER (WHERE state = 'HALF_CLOSED') AS half_closed_count,
                COUNT(*) FILTER (WHERE state = 'CLOSED')      AS closed_count,
                SUM(pnl_realized) FILTER (WHERE state = 'CLOSED') AS total_pnl,
                COUNT(*) FILTER (WHERE state = 'CLOSED' AND pnl_realized > 0) AS wins
            FROM scalp_positions
            """
        ).fetchone()
    return dict(row)


def fetch_closed_positions() -> list[ScalpPosition]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM scalp_positions WHERE state = 'CLOSED' ORDER BY id DESC"
        ).fetchall()
    return [_row_to_position(r) for r in rows]


def _row_to_position(row: sqlite3.Row) -> ScalpPosition:
    return ScalpPosition(
        id=row["id"],
        direction=row["direction"],
        entry_price=row["entry_price"],
        qty_btc=row["qty_btc"],
        qty_remaining=row["qty_remaining"],
        sl_price=row["sl_price"],
        tp1_price=row["tp1_price"],
        tp2_price=row["tp2_price"],
        sl_distance=row["sl_distance"],
        atr=row["atr"],
        notional_usd=row["notional_usd"],
        risk_usd=row["risk_usd"],
        state=row["state"],
        pnl_realized=row["pnl_realized"],
        candle_ts=row["candle_ts"],
        close_reason=row["close_reason"],
        exchange_order_id=row["exchange_order_id"],
        opened_at=datetime.fromisoformat(row["opened_at"]),
        closed_at=datetime.fromisoformat(row["closed_at"]) if row["closed_at"] else None,
    )
