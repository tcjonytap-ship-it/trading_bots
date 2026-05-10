import pytest
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
from scalping.models import ScalpPosition
from polymarket.models import SimulatedTrade, TradeSignal


@pytest.fixture
def temp_db():
    """Create a temporary SQLite database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        yield db_path


@pytest.fixture
def scalp_db_connection(temp_db):
    """Create a scalp DB connection with initialized schema."""
    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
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
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def polymarket_db_connection(temp_db):
    """Create a polymarket DB connection with initialized schema."""
    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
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
    conn.commit()
    yield conn
    conn.close()


class TestScalpPositionDB:
    """Tests for scalp position database operations."""

    def test_insert_position(self, scalp_db_connection):
        """Inserting a position should return valid ID."""
        pos = ScalpPosition(
            direction="LONG",
            entry_price=50000.0,
            qty_btc=0.1,
            qty_remaining=0.1,
            sl_price=49500.0,
            tp1_price=50500.0,
            tp2_price=51000.0,
            sl_distance=500.0,
            atr=400.0,
            notional_usd=5000.0,
            risk_usd=250.0,
            state="OPEN",
            opened_at=datetime.now(timezone.utc),
        )

        cursor = scalp_db_connection.execute(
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
        scalp_db_connection.commit()

        assert cursor.lastrowid > 0

    def test_fetch_open_position(self, scalp_db_connection):
        """Should fetch only non-CLOSED positions."""
        # Insert multiple positions
        positions_data = [
            ("LONG", 50000.0, 0.1, 0.1, 49500.0, 50500.0, 51000.0, 500.0, 400.0, 5000.0, 250.0, "OPEN"),
            ("SHORT", 51000.0, 0.1, 0.1, 51500.0, 50500.0, 50000.0, 500.0, 400.0, 5000.0, 250.0, "HALF_CLOSED"),
            ("LONG", 49000.0, 0.1, 0.0, 48500.0, 49500.0, 50000.0, 500.0, 400.0, 5000.0, 250.0, "CLOSED"),
        ]

        for direction, entry, qty_btc, qty_rem, sl, tp1, tp2, sl_dist, atr, notional, risk, state in positions_data:
            scalp_db_connection.execute(
                """
                INSERT INTO scalp_positions
                    (direction, entry_price, qty_btc, qty_remaining, sl_price, tp1_price, tp2_price,
                     sl_distance, atr, notional_usd, risk_usd, state, pnl_realized, candle_ts,
                     close_reason, exchange_order_id, opened_at, closed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (direction, entry, qty_btc, qty_rem, sl, tp1, tp2, sl_dist, atr, notional, risk,
                 state, 0.0, 0, None, None, datetime.now(timezone.utc).isoformat(), None),
            )
        scalp_db_connection.commit()

        # Fetch open position
        row = scalp_db_connection.execute(
            "SELECT * FROM scalp_positions WHERE state != 'CLOSED' ORDER BY id DESC LIMIT 1"
        ).fetchone()

        assert row is not None
        assert row["state"] in ("OPEN", "HALF_CLOSED")
        # Should get the HALF_CLOSED one (most recent non-CLOSED)
        assert row["state"] == "HALF_CLOSED"

    def test_update_position(self, scalp_db_connection):
        """Updating a position should modify all fields correctly."""
        # Insert initial position
        scalp_db_connection.execute(
            """
            INSERT INTO scalp_positions
                (direction, entry_price, qty_btc, qty_remaining, sl_price, tp1_price, tp2_price,
                 sl_distance, atr, notional_usd, risk_usd, state, pnl_realized, candle_ts,
                 close_reason, exchange_order_id, opened_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("LONG", 50000.0, 0.1, 0.1, 49500.0, 50500.0, 51000.0, 500.0, 400.0, 5000.0, 250.0,
             "OPEN", 0.0, 0, None, "order_123", datetime.now(timezone.utc).isoformat(), None),
        )
        scalp_db_connection.commit()

        # Update position
        scalp_db_connection.execute(
            """
            UPDATE scalp_positions
            SET state = ?, qty_remaining = ?, pnl_realized = ?, close_reason = ?, closed_at = ?
            WHERE id = 1
            """,
            ("CLOSED", 0.0, 100.0, "TP2", datetime.now(timezone.utc).isoformat()),
        )
        scalp_db_connection.commit()

        # Verify update
        row = scalp_db_connection.execute("SELECT * FROM scalp_positions WHERE id = 1").fetchone()
        assert row["state"] == "CLOSED"
        assert row["qty_remaining"] == 0.0
        assert row["pnl_realized"] == 100.0
        assert row["close_reason"] == "TP2"

    def test_fetch_positions_by_state(self, scalp_db_connection):
        """Should filter positions by state correctly."""
        # Insert positions in different states
        states = ["OPEN", "OPEN", "HALF_CLOSED", "CLOSED"]
        for i, state in enumerate(states):
            scalp_db_connection.execute(
                """
                INSERT INTO scalp_positions
                    (direction, entry_price, qty_btc, qty_remaining, sl_price, tp1_price, tp2_price,
                     sl_distance, atr, notional_usd, risk_usd, state, pnl_realized, candle_ts,
                     close_reason, exchange_order_id, opened_at, closed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("LONG", 50000.0+i*1000, 0.1, 0.1, 49500.0, 50500.0, 51000.0, 500.0, 400.0,
                 5000.0, 250.0, state, 0.0, 0, None, None,
                 datetime.now(timezone.utc).isoformat(), None),
            )
        scalp_db_connection.commit()

        # Count OPEN positions
        open_count = scalp_db_connection.execute(
            "SELECT COUNT(*) as cnt FROM scalp_positions WHERE state = 'OPEN'"
        ).fetchone()["cnt"]
        assert open_count == 2

        # Count CLOSED positions
        closed_count = scalp_db_connection.execute(
            "SELECT COUNT(*) as cnt FROM scalp_positions WHERE state = 'CLOSED'"
        ).fetchone()["cnt"]
        assert closed_count == 1


class TestPolymarketTradeDB:
    """Tests for Polymarket trade database operations."""

    def test_insert_trade(self, polymarket_db_connection):
        """Inserting a trade should return valid ID."""
        now = datetime.now(timezone.utc)
        trade = SimulatedTrade(
            condition_id="0x123",
            gamma_id="456",
            question="Will it happen?",
            side="BUY_YES",
            token_id="0xtoken",
            fill_price=0.65,
            stake=100.0,
            shares=153.8,
            est_prob=0.70,
            edge=0.05,
            status="open",
            opened_at=now,
        )

        cursor = polymarket_db_connection.execute(
            """
            INSERT INTO trades
                (condition_id, gamma_id, question, side, token_id, fill_price, stake, shares,
                 est_prob, edge, status, pnl, opened_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade.condition_id, trade.gamma_id, trade.question, trade.side, trade.token_id,
                trade.fill_price, trade.stake, trade.shares, trade.est_prob, trade.edge,
                trade.status, trade.pnl, trade.opened_at.isoformat(), None,
            ),
        )
        polymarket_db_connection.commit()

        assert cursor.lastrowid > 0

    def test_fetch_trades_by_status(self, polymarket_db_connection):
        """Should filter trades by status correctly."""
        now = datetime.now(timezone.utc)
        statuses = ["open", "open", "won", "lost"]

        for i, status in enumerate(statuses):
            polymarket_db_connection.execute(
                """
                INSERT INTO trades
                    (condition_id, gamma_id, question, side, token_id, fill_price, stake, shares,
                     est_prob, edge, status, pnl, opened_at, closed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"0x{i:03d}", str(i), f"Q{i}", "BUY_YES", f"0xt{i}",
                    0.50 + i*0.05, 100.0, 200.0, 0.60, 0.10, status,
                    50.0 if status == "won" else -100.0 if status == "lost" else None,
                    now.isoformat(), now.isoformat() if status != "open" else None,
                ),
            )
        polymarket_db_connection.commit()

        # Count by status
        open_count = polymarket_db_connection.execute(
            "SELECT COUNT(*) as cnt FROM trades WHERE status = 'open'"
        ).fetchone()["cnt"]
        assert open_count == 2

        won_count = polymarket_db_connection.execute(
            "SELECT COUNT(*) as cnt FROM trades WHERE status = 'won'"
        ).fetchone()["cnt"]
        assert won_count == 1

        lost_count = polymarket_db_connection.execute(
            "SELECT COUNT(*) as cnt FROM trades WHERE status = 'lost'"
        ).fetchone()["cnt"]
        assert lost_count == 1

    def test_update_trade_status(self, polymarket_db_connection):
        """Updating trade status should work correctly."""
        now = datetime.now(timezone.utc)

        # Insert trade
        polymarket_db_connection.execute(
            """
            INSERT INTO trades
                (condition_id, gamma_id, question, side, token_id, fill_price, stake, shares,
                 est_prob, edge, status, pnl, opened_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("0x123", "456", "Q", "BUY_YES", "0xt", 0.50, 100.0, 200.0, 0.60, 0.10,
             "open", None, now.isoformat(), None),
        )
        polymarket_db_connection.commit()

        # Update to won
        polymarket_db_connection.execute(
            """
            UPDATE trades
            SET status = ?, pnl = ?, closed_at = ?
            WHERE id = 1
            """,
            ("won", 100.0, now.isoformat()),
        )
        polymarket_db_connection.commit()

        # Verify
        row = polymarket_db_connection.execute("SELECT * FROM trades WHERE id = 1").fetchone()
        assert row["status"] == "won"
        assert row["pnl"] == 100.0
        assert row["closed_at"] is not None

    def test_insert_signal(self, polymarket_db_connection):
        """Inserting a signal should record it correctly."""
        now = datetime.now(timezone.utc)
        signal = TradeSignal(
            condition_id="0xcond123",
            gamma_id="12345",
            question="Will BTC be above 50k?",
            side="BUY_YES",
            token_id="0xtoken",
            market_price=0.65,
            fill_price=0.65,
            est_prob=0.70,
            edge=0.05,
            stake=100.0,
            timestamp=now,
        )

        polymarket_db_connection.execute(
            """
            INSERT INTO signals
                (condition_id, question, market_price, est_prob, edge, acted_on, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal.condition_id, signal.question, signal.market_price,
                signal.est_prob, signal.edge, 1, signal.timestamp.isoformat(),
            ),
        )
        polymarket_db_connection.commit()

        # Verify
        row = polymarket_db_connection.execute(
            "SELECT * FROM signals WHERE condition_id = ?", (signal.condition_id,)
        ).fetchone()
        assert row is not None
        assert row["est_prob"] == 0.70
        assert row["edge"] == 0.05
        assert row["acted_on"] == 1

    def test_pnl_calculation_from_db(self, polymarket_db_connection):
        """Should calculate total PnL from DB trades."""
        now = datetime.now(timezone.utc)
        trades_data = [
            ("won", 50.0),
            ("won", 75.0),
            ("lost", -100.0),
            ("lost", -30.0),
        ]

        for status, pnl in trades_data:
            polymarket_db_connection.execute(
                """
                INSERT INTO trades
                    (condition_id, gamma_id, question, side, token_id, fill_price, stake, shares,
                     est_prob, edge, status, pnl, opened_at, closed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("0x1", "1", "Q", "BUY_YES", "0xt", 0.50, 100.0, 200.0, 0.60, 0.10,
                 status, pnl, now.isoformat(), now.isoformat()),
            )
        polymarket_db_connection.commit()

        # Calculate total realized PnL
        result = polymarket_db_connection.execute(
            "SELECT COALESCE(SUM(pnl), 0.0) as total_pnl FROM trades WHERE status IN ('won', 'lost')"
        ).fetchone()

        expected = 50.0 + 75.0 - 100.0 - 30.0
        assert result["total_pnl"] == pytest.approx(expected)

    def test_db_indexes_exist(self, polymarket_db_connection):
        """Database should have required indexes for performance."""
        # Check for idx_trades_status
        indexes = polymarket_db_connection.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
        ).fetchall()
        index_names = [idx["name"] for idx in indexes]

        assert "idx_trades_status" in index_names
        assert "idx_trades_condition" in index_names
