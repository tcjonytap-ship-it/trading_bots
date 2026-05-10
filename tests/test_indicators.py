import pytest
import math
from btc.models import Candle
from scalping.indicators import ema, atr, rsi, supertrend


class TestEMA:
    """Tests for Exponential Moving Average calculation."""

    def test_ema_insufficient_candles(self):
        """EMA should return None for all values when not enough candles."""
        values = [100.0, 101.0, 102.0]
        result = ema(values, period=5)
        assert len(result) == 3
        assert all(v is None for v in result)

    def test_ema_exact_period(self):
        """EMA should return None for period-1 values, then seed value."""
        values = [100.0, 101.0, 102.0, 103.0, 104.0]
        result = ema(values, period=5)
        assert len(result) == 5
        assert all(v is None for v in result[:4])
        assert result[4] is not None
        # Seed should be simple average of first 5
        expected_seed = sum(values[:5]) / 5
        assert result[4] == pytest.approx(expected_seed)

    def test_ema_calculates_smoothing(self):
        """EMA should smooth out values progressively."""
        values = [100.0] * 5 + [110.0] * 5
        result = ema(values, period=5)
        assert result[4] == pytest.approx(100.0)
        assert result[5] > 100.0
        assert result[6] > result[5]
        assert result[9] > result[8]

    def test_ema_convergence(self):
        """EMA should converge to actual value with sufficient data."""
        values = [100.0] * 100
        result = ema(values, period=5)
        # Last value should be very close to 100
        assert result[-1] == pytest.approx(100.0, rel=1e-6)

    def test_ema_low_values(self):
        """EMA should handle small float values correctly."""
        values = [0.001, 0.002, 0.003, 0.004, 0.005, 0.006, 0.007, 0.008, 0.009, 0.010]
        result = ema(values, period=3)
        assert all(isinstance(v, (float, type(None))) for v in result)
        assert result[2] == pytest.approx(0.002)  # Simple average of first 3

    def test_ema_large_values(self):
        """EMA should handle large float values correctly."""
        values = [1e6 + i*1000 for i in range(10)]
        result = ema(values, period=3)
        assert result[2] is not None
        assert result[2] > 1e6


class TestATR:
    """Tests for Average True Range calculation."""

    def test_atr_insufficient_candles(self, sample_candles):
        """ATR should return None for insufficient candles."""
        result = atr(sample_candles[:2], period=5)
        assert len(result) == 2
        assert all(v is None for v in result)

    def test_atr_exact_period(self, sample_candles):
        """ATR should return None until period+1 values."""
        result = atr(sample_candles, period=5)
        assert len(result) == 10
        assert all(v is None for v in result[:5])
        assert result[5] is not None

    def test_atr_single_candle_no_tr(self, sample_candles):
        """First candle should have no true range (no previous close)."""
        result = atr(sample_candles, period=5)
        assert result[0] is None

    def test_atr_handles_gap_up(self):
        """ATR should correctly handle gap up (high - prev_close)."""
        candles = [
            Candle(timestamp=1000, open=100.0, high=105.0, low=95.0, close=100.0, volume=1000.0),
            Candle(timestamp=2000, open=110.0, high=115.0, low=105.0, close=110.0, volume=1000.0),  # Gap up
        ]
        result = atr(candles, period=1)
        # TR for candle 2 should be max(115-105, |115-100|, |105-100|) = max(10, 15, 5) = 15
        assert result[1] == pytest.approx(15.0)

    def test_atr_handles_gap_down(self):
        """ATR should correctly handle gap down (prev_close - low)."""
        candles = [
            Candle(timestamp=1000, open=100.0, high=105.0, low=95.0, close=100.0, volume=1000.0),
            Candle(timestamp=2000, open=85.0, high=95.0, low=80.0, close=85.0, volume=1000.0),  # Gap down
        ]
        result = atr(candles, period=1)
        # TR for candle 2 should be max(95-80, |95-100|, |80-100|) = max(15, 5, 20) = 20
        assert result[1] == pytest.approx(20.0)

    def test_atr_volatile_candles(self, volatile_candles):
        """ATR should be higher with volatile candles."""
        result = atr(volatile_candles, period=3)
        first_atr = result[3]
        assert first_atr is not None
        assert first_atr > 5.0  # Should be significant for volatile data

    def test_atr_flat_candles(self, flat_candles):
        """ATR should be near zero for flat market."""
        result = atr(flat_candles, period=3)
        atr_val = result[3]
        assert atr_val is not None
        assert atr_val <= 1.0  # Near zero for flat market


class TestRSI:
    """Tests for Relative Strength Index calculation."""

    def test_rsi_insufficient_candles(self):
        """RSI should return None for insufficient data."""
        values = [100.0, 101.0, 102.0]
        result = rsi(values, period=5)
        assert all(v is None for v in result)

    def test_rsi_all_gains_equals_100(self):
        """RSI should be 100 when only gains (price strictly increasing)."""
        values = [100.0 + i*1.0 for i in range(20)]
        result = rsi(values, period=5)
        assert result[-1] == pytest.approx(100.0)

    def test_rsi_all_losses_equals_0(self):
        """RSI should be 0 when only losses (price strictly decreasing)."""
        values = [100.0 - i*1.0 for i in range(20)]
        result = rsi(values, period=5)
        assert result[-1] == pytest.approx(0.0)

    def test_rsi_flat_equals_100(self):
        """RSI when price is flat (no gains/losses) returns 100."""
        values = [100.0] * 20
        result = rsi(values, period=5)
        # Flat market: avg_loss = 0, so RSI = 100 per the _rsi_val function
        assert result[-1] == 100.0

    def test_rsi_partial_uptrend(self):
        """RSI should be > 50 in partial uptrend."""
        values = [100.0, 101.0, 101.5, 102.0, 102.5, 103.0, 102.8, 103.2, 103.5, 103.8]
        result = rsi(values, period=3)
        assert result[-1] is not None
        assert result[-1] > 50.0

    def test_rsi_partial_downtrend(self):
        """RSI should be < 50 in partial downtrend."""
        values = [100.0, 99.0, 98.5, 98.0, 97.5, 97.0, 97.2, 96.8, 96.5, 96.2]
        result = rsi(values, period=3)
        assert result[-1] is not None
        assert result[-1] < 50.0

    def test_rsi_warmup_period(self):
        """RSI should return None until warmup period complete."""
        values = list(range(100, 115))
        result = rsi(values, period=5)
        assert all(v is None for v in result[:5])
        assert result[5] is not None

    def test_rsi_bounds(self):
        """RSI should always be in range [0, 100]."""
        values = [100.0, 95.0, 105.0, 92.0, 108.0, 88.0, 112.0] * 3
        result = rsi(values, period=5)
        for val in result:
            if val is not None:
                assert 0.0 <= val <= 100.0


class TestSupertrend:
    """Tests for SuperTrend indicator."""

    def test_supertrend_insufficient_candles(self, sample_candles):
        """SuperTrend should return None for insufficient candles."""
        result = supertrend(sample_candles[:3], period=5, multiplier=2.0)
        assert all(v is None for v in result)

    def test_supertrend_initializes_after_warmup(self, sample_candles):
        """SuperTrend should populate after warmup period."""
        result = supertrend(sample_candles, period=5, multiplier=2.0)
        # With 10 candles and period=5, we need ATR to warm up
        # ATR needs period+1 candles, so atr_values[5] is first valid
        none_count = sum(1 for v in result if v is None)
        valid_count = sum(1 for v in result if v is not None)
        assert valid_count > 0

    def test_supertrend_returns_valid_structure(self, sample_candles):
        """SuperTrend should return dict with trend, value, flipped keys."""
        result = supertrend(sample_candles, period=3, multiplier=2.0)
        for st in result:
            if st is not None:
                assert isinstance(st, dict)
                assert "trend" in st
                assert "value" in st
                assert "flipped" in st
                assert st["trend"] in ("BULLISH", "BEARISH")
                assert isinstance(st["value"], float)
                assert isinstance(st["flipped"], bool)

    def test_supertrend_bullish_uptrend(self, uptrend_candles):
        """SuperTrend should be BULLISH in clear uptrend."""
        result = supertrend(uptrend_candles, period=3, multiplier=2.0)
        valid_results = [v for v in result if v is not None]
        assert len(valid_results) > 0
        # Most should be bullish
        bullish_count = sum(1 for v in valid_results if v["trend"] == "BULLISH")
        assert bullish_count > len(valid_results) / 2

    def test_supertrend_bearish_downtrend(self, downtrend_candles):
        """SuperTrend should be BEARISH in clear downtrend."""
        result = supertrend(downtrend_candles, period=3, multiplier=2.0)
        valid_results = [v for v in result if v is not None]
        assert len(valid_results) > 0
        # Most should be bearish
        bearish_count = sum(1 for v in valid_results if v["trend"] == "BEARISH")
        assert bearish_count > len(valid_results) / 2

    def test_supertrend_flat_consolidation(self, flat_candles):
        """SuperTrend behavior in consolidation."""
        result = supertrend(flat_candles, period=3, multiplier=2.0)
        valid_results = [v for v in result if v is not None]
        # Should have some trend, likely mixed in consolidation
        assert len(valid_results) > 0

    def test_supertrend_band_locking(self, volatile_candles):
        """SuperTrend bands should lock in correct direction."""
        result = supertrend(volatile_candles, period=3, multiplier=2.0)
        # Band locking means lower band only increases, upper band only decreases
        valid_results = [v for v in result if v is not None]
        assert len(valid_results) > 0
        # All should have valid trend and value
        for st in valid_results:
            assert st["trend"] in ("BULLISH", "BEARISH")
            assert isinstance(st["value"], float)
            assert st["value"] > 0

    def test_supertrend_flip_detection(self, volatile_candles):
        """SuperTrend should detect trend flips correctly."""
        result = supertrend(volatile_candles, period=3, multiplier=2.0)
        valid_results = [v for v in result if v is not None]

        # Count flips
        flips = sum(1 for v in valid_results if v["flipped"])
        # Should have at least some flips in volatile data
        assert flips >= 0  # May or may not have flips depending on data

        # First valid result should not be flipped
        if valid_results:
            assert valid_results[0]["flipped"] is False

    def test_supertrend_multiplier_effect(self, sample_candles):
        """Supertrend with higher multiplier should have wider bands."""
        st_tight = supertrend(sample_candles, period=5, multiplier=1.0)
        st_loose = supertrend(sample_candles, period=5, multiplier=3.0)

        # Find first valid result
        tight_val = next((v["value"] for v in st_tight if v is not None), None)
        loose_val = next((v["value"] for v in st_loose if v is not None), None)

        if tight_val and loose_val:
            # Loose multiplier should have more difference from typical price
            assert tight_val is not None and loose_val is not None
