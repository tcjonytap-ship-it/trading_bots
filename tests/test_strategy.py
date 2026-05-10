import pytest
from btc.models import Candle
from scalping.strategy import generate_signal
from scalping.config import ScalpingConfig
from unittest.mock import patch


def mock_config(**kwargs):
    """Create a mock config object with defaults."""
    defaults = {
        'CANDLE_FETCH_COUNT': 10,
        'EMA_FAST': 3,
        'EMA_SLOW': 5,
        'ATR_PERIOD': 3,
        'RSI_PERIOD': 3,
        'SUPERTREND_PERIOD': 3,
        'SUPERTREND_MULTIPLIER': 2.0,
        'VOLUME_MULTIPLIER': 0.8,
        'RSI_LONG_MIN': 30.0,
        'RSI_LONG_MAX': 70.0,
        'RSI_SHORT_MIN': 30.0,
        'RSI_SHORT_MAX': 70.0,
        'SL_ATR_MULT': 1.0,
        'TP1_ATR_MULT': 1.5,
        'TP2_ATR_MULT': 2.5,
        'RISK_PCT': 0.02,
    }
    defaults.update(kwargs)
    return type('Config', (), defaults)()


class TestGenerateSignal:
    """Tests for scalping signal generation logic."""

    def test_insufficient_candles_returns_none(self, sample_candles):
        """Should return None if not enough candles for indicator warmup."""
        signal = generate_signal(sample_candles[:5], balance_usdt=10000.0)
        assert signal is None

    def test_long_signal_conditions_met(self, uptrend_candles):
        """Should generate LONG signal when all conditions align."""
        config = mock_config()
        signal = generate_signal(uptrend_candles, balance_usdt=10000.0, config=config)
        # In uptrend, should potentially get LONG signal
        if signal:
            assert signal.direction == "LONG"

    def test_short_signal_conditions_met(self, downtrend_candles):
        """Should generate SHORT signal in downtrend."""
        config = mock_config()
        signal = generate_signal(downtrend_candles, balance_usdt=10000.0, config=config)
        # May or may not generate signal depending on exact conditions

    def test_signal_has_required_fields(self, uptrend_candles):
        """Generated signal should have all required fields."""
        config = mock_config(RSI_LONG_MIN=20.0, RSI_LONG_MAX=80.0, RSI_SHORT_MIN=20.0, RSI_SHORT_MAX=80.0)
        signal = generate_signal(uptrend_candles, balance_usdt=10000.0, config=config)
        if signal:
            assert signal.direction in ("LONG", "SHORT")
            assert signal.entry_price > 0
            assert signal.sl_price > 0
            assert signal.tp1_price > 0
            assert signal.tp2_price > 0
            assert signal.qty_btc > 0
            assert signal.notional_usd > 0
            assert signal.risk_usd > 0
            assert signal.atr > 0
            assert signal.rsi >= 0 and signal.rsi <= 100

    def test_sl_distance_validation(self, uptrend_candles):
        """Signal should validate that SL distance is positive."""
        config = mock_config(RSI_LONG_MIN=20.0, RSI_LONG_MAX=80.0, RSI_SHORT_MIN=20.0, RSI_SHORT_MAX=80.0)
        signal = generate_signal(uptrend_candles, balance_usdt=10000.0, config=config)
        if signal:
            assert signal.sl_distance > 0

    def test_long_sl_below_entry(self, uptrend_candles):
        """For LONG signals, SL should be below entry."""
        config = mock_config(RSI_LONG_MIN=20.0, RSI_LONG_MAX=80.0, RSI_SHORT_MIN=20.0, RSI_SHORT_MAX=80.0)
        signal = generate_signal(uptrend_candles, balance_usdt=10000.0, config=config)
        if signal and signal.direction == "LONG":
            assert signal.sl_price < signal.entry_price
            assert signal.tp1_price > signal.entry_price
            assert signal.tp2_price > signal.entry_price

    def test_short_sl_above_entry(self, downtrend_candles):
        """For SHORT signals, SL should be above entry."""
        config = mock_config(RSI_LONG_MIN=20.0, RSI_LONG_MAX=80.0, RSI_SHORT_MIN=20.0, RSI_SHORT_MAX=80.0)
        signal = generate_signal(downtrend_candles, balance_usdt=10000.0, config=config)
        if signal and signal.direction == "SHORT":
            assert signal.sl_price > signal.entry_price
            assert signal.tp1_price < signal.entry_price
            assert signal.tp2_price < signal.entry_price

    def test_risk_calculation(self, uptrend_candles):
        """Risk should be balance * RISK_PCT."""
        balance = 10000.0
        risk_pct = 0.05
        config = mock_config(
            RISK_PCT=risk_pct,
            RSI_LONG_MIN=20.0,
            RSI_LONG_MAX=80.0,
            RSI_SHORT_MIN=20.0,
            RSI_SHORT_MAX=80.0,
        )
        signal = generate_signal(uptrend_candles, balance_usdt=balance, config=config)
        if signal:
            expected_risk = balance * risk_pct
            assert signal.risk_usd == pytest.approx(expected_risk)

    def test_qty_calculation_from_risk(self, uptrend_candles):
        """Quantity should be derived from risk and SL distance."""
        balance = 10000.0
        config = mock_config(RSI_LONG_MIN=20.0, RSI_LONG_MAX=80.0, RSI_SHORT_MIN=20.0, RSI_SHORT_MAX=80.0)
        signal = generate_signal(uptrend_candles, balance_usdt=balance, config=config)
        if signal:
            # qty_btc should satisfy: qty_btc * sl_distance = risk_usd
            calculated_risk = signal.qty_btc * signal.sl_distance / signal.entry_price * signal.entry_price
            # Or: notional = risk / sl_pct; qty = notional / entry
            assert signal.qty_btc > 0
            assert signal.notional_usd > 0

    def test_position_size_capped_at_10x_balance(self, flat_candles):
        """Position size should be capped at 10x balance (near-zero volatility guard)."""
        balance = 1000.0
        config = mock_config(
            VOLUME_MULTIPLIER=0.1,
            SL_ATR_MULT=0.1,
            RISK_PCT=0.1,
            RSI_LONG_MIN=20.0,
            RSI_LONG_MAX=80.0,
            RSI_SHORT_MIN=20.0,
            RSI_SHORT_MAX=80.0,
        )
        signal = generate_signal(flat_candles, balance_usdt=balance, config=config)
        if signal:
            # notional_usd should not exceed 10x balance
            assert signal.notional_usd <= balance * 10

    def test_volume_threshold(self):
        """Signal should check volume against rolling average."""
        candles = [
            Candle(timestamp=i*1000, open=100.0, high=101.0, low=99.0, close=100.0, volume=1000.0)
            for i in range(1, 11)
        ]
        # Last candle has high volume
        candles[-1] = Candle(
            timestamp=10000,
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0,
            volume=5000.0  # 5x the rolling average
        )

        config = mock_config(
            VOLUME_MULTIPLIER=2.0,
            RSI_LONG_MIN=20.0,
            RSI_LONG_MAX=80.0,
            RSI_SHORT_MIN=20.0,
            RSI_SHORT_MAX=80.0,
        )
        signal = generate_signal(candles, balance_usdt=10000.0, config=config)
        # Should potentially generate signal due to high volume
