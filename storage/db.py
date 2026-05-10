from __future__ import annotations
import sqlite3
from datetime import datetime
from pathlib import Path
from config import config
from polymarket.models import TradeSignal, SimulatedTrade

_DB_PATH = config.DB_PATH


def _conn() -> sqlite3.Connection:
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS signals (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            condition_id TEXT NOT NULL,
            question    TEXT NOT NULL,
            market_price REAL NOT NULL,
            est_prob    REAL NOT NULL,
            edge        REAL NOT NULL,
            acted_on    INTEGER NOT NULL DEFAULT 0,
            timestamp   TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS trades (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            condition_id TEXT NOT NULL,
            gamma_id    TEXT,
            question    TEXT NOT NULL,
            side        TEXT NOT NULL,
            token_id    TEXT NOT NULL,
            fill_price  REAL NOT NULL,
            stake       REAL NOT NULL,
            shares      REAL NOT NULL,
            est_prob    REAL NOT NULL,
            edge        REAL NOT NULL,
            status      TEXT NOT NULL DEFAULT 'open',
            pnl         REAL,
            opened_at   TEXT NOT NULL,
            closed_at   TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
        CREATE INDEX IF NOT EXISTS idx_trades_condition ON trades(condition_id);
        """)
        # Migrate existing DB: add gamma_id column if it doesn't exist yet
        cols = {row[1] for row in conn.execute("PRAGMA table_info(trades)")}
        if "gamma_id" not in cols:
            conn.execute("ALTER TABLE trades ADD COLUMN gamma_id TEXT")


def insert_signal(signal: TradeSignal, acted_on: bool) -> None:
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO signals
                (condition_id, question, market_price, est_prob, edge, acted_on, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal.condition_id,
                signal.question,
                signal.market_price,
                signal.est_prob,
                signal.edge,
                int(acted_on),
                signal.timestamp.isoformat(),
            ),
        )


def insert_trade(trade: SimulatedTrade) -> int:
    with _conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO trades
                (condition_id, gamma_id, question, side, token_id, fill_price, stake, shares,
                 est_prob, edge, status, pnl, opened_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade.condition_id,
                trade.gamma_id,
                trade.question,
                trade.side,
                trade.token_id,
                trade.fill_price,
                trade.stake,
                trade.shares,
                trade.est_prob,
                trade.edge,
                trade.status,
                trade.pnl,
                trade.opened_at.isoformat(),
                trade.closed_at.isoformat() if trade.closed_at else None,
            ),
        )
        return cursor.lastrowid


def fetch_open_trades() -> list[SimulatedTrade]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM trades WHERE status = 'open'"
        ).fetchall()
    return [_row_to_trade(r) for r in rows]


def update_trade_status(trade_id: int, status: str, pnl: float) -> None:
    with _conn() as conn:
        conn.execute(
            """
            UPDATE trades
            SET status = ?, pnl = ?, closed_at = ?
            WHERE id = ?
            """,
            (status, pnl, datetime.utcnow().isoformat(), trade_id),
        )


def get_portfolio_summary() -> dict:
    with _conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE status = 'open')   AS open_count,
                COUNT(*) FILTER (WHERE status = 'won')    AS won_count,
                COUNT(*) FILTER (WHERE status = 'lost')   AS lost_count,
                SUM(stake) FILTER (WHERE status = 'open') AS open_exposure,
                SUM(pnl)   FILTER (WHERE status IN ('won','lost')) AS total_pnl
            FROM trades
            """
        ).fetchone()
    return dict(row)


def _row_to_trade(row: sqlite3.Row) -> SimulatedTrade:
    return SimulatedTrade(
        id=row["id"],
        condition_id=row["condition_id"],
        gamma_id=row["gamma_id"] if "gamma_id" in row.keys() else None,
        question=row["question"],
        side=row["side"],
        token_id=row["token_id"],
        fill_price=row["fill_price"],
        stake=row["stake"],
        shares=row["shares"],
        est_prob=row["est_prob"],
        edge=row["edge"],
        status=row["status"],
        pnl=row["pnl"],
        opened_at=datetime.fromisoformat(row["opened_at"]),
        closed_at=datetime.fromisoformat(row["closed_at"]) if row["closed_at"] else None,
    )
