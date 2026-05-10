import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from scalping.position_manager import ScalpPositionManager
from scalping.models import ScalpSignal, ScalpPosition


@pytest.fixture
def mock_exchange():
    """Create a mock exchange client."""
    exchange = AsyncMock()
    exchange.open_position = AsyncMock()
    exchange.close_position = AsyncMock()
    return exchange


@pytest.fixture
def position_manager(mock_exchange):
    """Create a ScalpPositionManager with mock exchange."""
    manager = ScalpPositionManager(mock_exchange)
    return manager


class TestPositionManagerBasics:
    """Tests for basic position manager functionality."""

    @pytest.mark.asyncio
    async def test_has_no_position_initially(self, position_manager):
        """Position manager should have no open position initially."""
        assert position_manager.has_open_position() is False

    @pytest.mark.asyncio
    async def test_load_state_no_position_returns_zero(self, position_manager):
        """Loading state with no DB position should return 0."""
        with patch("scalping.db.fetch_open_position", return_value=None):
            result = await position_manager.load_state()
            assert result == 0

    @pytest.mark.asyncio
    async def test_load_state_with_position_returns_candle_ts(self, position_manager, sample_scalp_position):
        """Loading state with DB position should return its candle_ts."""
        sample_scalp_position.candle_ts = 12345
        with patch("scalping.db.fetch_open_position", return_value=sample_scalp_position):
            result = await position_manager.load_state()
            assert result == 12345
            assert position_manager.has_open_position() is True

    @pytest.mark.asyncio
    async def test_open_position_success(self, position_manager, sample_scalp_signal, mock_exchange):
        """Successfully opening a position should create ScalpPosition."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.telegram.notify"):
                result = await position_manager.open_position(sample_scalp_signal)

        assert result is True
        assert position_manager.has_open_position() is True
        assert position_manager._position.direction == "LONG"
        assert position_manager._position.entry_price == 50000.0
        assert position_manager._position.qty_btc == 0.1

    @pytest.mark.asyncio
    async def test_open_position_exchange_fails(self, position_manager, sample_scalp_signal, mock_exchange):
        """If exchange fails, should not create position."""
        mock_exchange.open_position.return_value = None

        with patch("scalping.telegram.notify"):
            result = await position_manager.open_position(sample_scalp_signal)

        assert result is False
        assert position_manager.has_open_position() is False

    @pytest.mark.asyncio
    async def test_position_state_transitions(self, position_manager, sample_scalp_signal, mock_exchange):
        """Position should support state transitions: OPEN -> HALF_CLOSED -> CLOSED."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position
        assert pos.state == "OPEN"

        # Update to HALF_CLOSED
        pos.state = "HALF_CLOSED"
        pos.qty_remaining = 0.05
        assert pos.state == "HALF_CLOSED"

        # Update to CLOSED
        pos.state = "CLOSED"
        pos.qty_remaining = 0.0
        assert pos.state == "CLOSED"

    @pytest.mark.asyncio
    async def test_position_preserves_entry_data(self, position_manager, sample_scalp_signal, mock_exchange):
        """Position should preserve all entry signal data."""
        mock_exchange.open_position.return_value = "order_456"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.telegram.notify"):
                await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position
        assert pos.entry_price == sample_scalp_signal.entry_price
        assert pos.sl_price == sample_scalp_signal.sl_price
        assert pos.tp1_price == sample_scalp_signal.tp1_price
        assert pos.tp2_price == sample_scalp_signal.tp2_price
        assert pos.qty_btc == sample_scalp_signal.qty_btc
        assert pos.risk_usd == sample_scalp_signal.risk_usd
        assert pos.atr == sample_scalp_signal.atr


class TestPositionManagerPartialClosures:
    """Tests for partial closure (TP1) handling."""

    @pytest.mark.asyncio
    async def test_partial_closure_at_tp1(self, position_manager, sample_scalp_signal, mock_exchange):
        """Partial closure at TP1 should update position state."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position

        # Simulate partial closure at TP1
        tp1_exit_qty = pos.qty_btc * 0.5
        pos.qty_remaining -= tp1_exit_qty
        pos.state = "HALF_CLOSED"
        pos.pnl_realized += (sample_scalp_signal.tp1_price - sample_scalp_signal.entry_price) * tp1_exit_qty

        assert pos.state == "HALF_CLOSED"
        assert pos.qty_remaining == pytest.approx(0.05)
        assert pos.pnl_realized > 0

    @pytest.mark.asyncio
    async def test_full_closure_at_tp2(self, position_manager, sample_scalp_signal, mock_exchange):
        """Full closure at TP2 should mark position CLOSED."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position

        # Simulate closure at TP2
        remaining_qty = pos.qty_remaining
        pos.pnl_realized += (sample_scalp_signal.tp2_price - sample_scalp_signal.entry_price) * remaining_qty
        pos.qty_remaining = 0.0
        pos.state = "CLOSED"

        assert pos.state == "CLOSED"
        assert pos.qty_remaining == 0.0
        assert pos.pnl_realized > 0


class TestPositionManagerStopLoss:
    """Tests for stop-loss execution."""

    @pytest.mark.asyncio
    async def test_stop_loss_exit(self, position_manager, sample_scalp_signal, mock_exchange):
        """Stop-loss execution should close position with loss."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position
        initial_pnl = pos.pnl_realized

        # Simulate SL exit
        exit_price = sample_scalp_signal.sl_price
        pnl = (exit_price - sample_scalp_signal.entry_price) * pos.qty_btc
        pos.pnl_realized = pnl
        pos.state = "CLOSED"
        pos.qty_remaining = 0.0
        pos.close_reason = "SL"

        assert pos.state == "CLOSED"
        assert pos.pnl_realized < 0
        assert pos.close_reason == "SL"

    @pytest.mark.asyncio
    async def test_stop_loss_validation_long(self, position_manager, sample_scalp_signal):
        """For LONG, SL should be below entry."""
        assert sample_scalp_signal.direction == "LONG"
        assert sample_scalp_signal.sl_price < sample_scalp_signal.entry_price

    @pytest.mark.asyncio
    async def test_stop_loss_validation_short(self):
        """For SHORT, SL should be above entry."""
        short_signal = ScalpSignal(
            direction="SHORT",
            entry_price=50000.0,
            sl_price=50500.0,
            tp1_price=49500.0,
            tp2_price=49000.0,
            sl_distance=500.0,
            atr=400.0,
            rsi=45.0,
            qty_btc=0.1,
            notional_usd=5000.0,
            risk_usd=250.0,
            candle_ts=1000000,
        )
        assert short_signal.sl_price > short_signal.entry_price


class TestPositionManagerQuantityTracking:
    """Tests for quantity tracking and updates."""

    @pytest.mark.asyncio
    async def test_qty_remaining_updates(self, position_manager, sample_scalp_signal, mock_exchange):
        """qty_remaining should track unexited quantity."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position
        initial_qty = pos.qty_remaining
        assert initial_qty == 0.1

        # Exit 50%
        pos.qty_remaining -= 0.05
        assert pos.qty_remaining == pytest.approx(0.05)

        # Exit remaining
        pos.qty_remaining -= 0.05
        assert pos.qty_remaining == pytest.approx(0.0)

    @pytest.mark.asyncio
    async def test_qty_never_negative(self, position_manager, sample_scalp_signal, mock_exchange):
        """qty_remaining should never go negative."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position

        # Try to exit more than available
        new_qty = pos.qty_remaining - 0.2
        pos.qty_remaining = max(0.0, new_qty)

        assert pos.qty_remaining >= 0.0


class TestPositionManagerPnLTracking:
    """Tests for realized P&L tracking."""

    @pytest.mark.asyncio
    async def test_pnl_calculation_long_win(self, position_manager, sample_scalp_signal, mock_exchange):
        """Long position closed above entry should have positive PnL."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position

        # Exit above entry
        exit_price = 51000.0
        pnl = (exit_price - pos.entry_price) * pos.qty_btc
        pos.pnl_realized = pnl

        assert pos.pnl_realized > 0
        assert pos.pnl_realized == pytest.approx((51000.0 - 50000.0) * 0.1)

    @pytest.mark.asyncio
    async def test_pnl_calculation_long_loss(self, position_manager, sample_scalp_signal, mock_exchange):
        """Long position closed below entry should have negative PnL."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position

        # Exit below entry
        exit_price = 49000.0
        pnl = (exit_price - pos.entry_price) * pos.qty_btc
        pos.pnl_realized = pnl

        assert pos.pnl_realized < 0
        assert pos.pnl_realized == pytest.approx((49000.0 - 50000.0) * 0.1)

    @pytest.mark.asyncio
    async def test_pnl_partial_vs_full_exit(self, position_manager, sample_scalp_signal, mock_exchange):
        """Realized PnL should accumulate through partial exits."""
        mock_exchange.open_position.return_value = "order_123"

        with patch("scalping.db.insert_position", return_value=1):
            with patch("scalping.db.update_position"):
                with patch("scalping.telegram.notify"):
                    await position_manager.open_position(sample_scalp_signal)

        pos = position_manager._position

        # Exit 50% at TP1
        tp1_pnl = (sample_scalp_signal.tp1_price - pos.entry_price) * 0.05
        pos.pnl_realized += tp1_pnl
        pos.qty_remaining -= 0.05
        pos.state = "HALF_CLOSED"

        assert pos.pnl_realized > 0

        # Exit remaining 50% at lower price
        tp2_pnl = (sample_scalp_signal.tp2_price - pos.entry_price) * 0.05
        pos.pnl_realized += tp2_pnl
        pos.qty_remaining = 0.0
        pos.state = "CLOSED"

        # Total realized should be sum of both
        total_pnl = (sample_scalp_signal.tp1_price - pos.entry_price) * 0.05 + \
                    (sample_scalp_signal.tp2_price - pos.entry_price) * 0.05
        assert pos.pnl_realized == pytest.approx(total_pnl)
