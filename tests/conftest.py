import pytest
from datetime import datetime
from btc.models import Candle
from scalping.models import ScalpSignal, ScalpPosition
from polymarket.models import SimulatedTrade, TradeSignal


@pytest.fixture
def sample_candles() -> list[Candle]:
    """Sample candles with known values for testing indicators."""
    return [
        Candle(timestamp=1000, open=100.0, high=105.0, low=95.0, close=102.0, volume=1000.0),
        Candle(timestamp=2000, open=102.0, high=107.0, low=101.0, close=106.0, volume=1200.0),
        Candle(timestamp=3000, open=106.0, high=110.0, low=104.0, close=108.0, volume=1300.0),
        Candle(timestamp=4000, open=108.0, high=112.0, low=107.0, close=111.0, volume=1400.0),
        Candle(timestamp=5000, open=111.0, high=115.0, low=110.0, close=113.0, volume=1500.0),
        Candle(timestamp=6000, open=113.0, high=117.0, low=112.0, close=115.0, volume=1600.0),
        Candle(timestamp=7000, open=115.0, high=119.0, low=114.0, close=117.0, volume=1700.0),
        Candle(timestamp=8000, open=117.0, high=121.0, low=116.0, close=119.0, volume=1800.0),
        Candle(timestamp=9000, open=119.0, high=123.0, low=118.0, close=121.0, volume=1900.0),
        Candle(timestamp=10000, open=121.0, high=125.0, low=120.0, close=123.0, volume=2000.0),
    ]


@pytest.fixture
def volatile_candles() -> list[Candle]:
    """Candles with high volatility for testing indicators."""
    return [
        Candle(timestamp=1000, open=100.0, high=110.0, low=90.0, close=105.0, volume=2000.0),
        Candle(timestamp=2000, open=105.0, high=115.0, low=95.0, close=100.0, volume=2200.0),
        Candle(timestamp=3000, open=100.0, high=120.0, low=95.0, close=118.0, volume=2400.0),
        Candle(timestamp=4000, open=118.0, high=125.0, low=100.0, close=102.0, volume=2600.0),
        Candle(timestamp=5000, open=102.0, high=122.0, low=98.0, close=120.0, volume=2800.0),
        Candle(timestamp=6000, open=120.0, high=130.0, low=105.0, close=110.0, volume=3000.0),
        Candle(timestamp=7000, open=110.0, high=125.0, low=100.0, close=123.0, volume=3200.0),
        Candle(timestamp=8000, open=123.0, high=135.0, low=115.0, close=118.0, volume=3400.0),
        Candle(timestamp=9000, open=118.0, high=128.0, low=108.0, close=125.0, volume=3600.0),
        Candle(timestamp=10000, open=125.0, high=138.0, low=120.0, close=130.0, volume=3800.0),
    ]


@pytest.fixture
def flat_candles() -> list[Candle]:
    """Candles with minimal volatility (consolidation)."""
    return [
        Candle(timestamp=i*1000, open=100.0, high=100.5, low=99.5, close=100.0, volume=500.0)
        for i in range(1, 11)
    ]


@pytest.fixture
def uptrend_candles() -> list[Candle]:
    """Candles showing clear uptrend."""
    return [
        Candle(timestamp=i*1000, open=100.0+i*2, high=102.0+i*2, low=99.0+i*2, close=101.0+i*2, volume=1000.0)
        for i in range(1, 11)
    ]


@pytest.fixture
def downtrend_candles() -> list[Candle]:
    """Candles showing clear downtrend."""
    return [
        Candle(timestamp=i*1000, open=150.0-i*2, high=151.0-i*2, low=149.0-i*2, close=150.0-i*2, volume=1000.0)
        for i in range(1, 11)
    ]


@pytest.fixture
def sample_scalp_signal() -> ScalpSignal:
    """Sample scalp signal for testing position management."""
    return ScalpSignal(
        direction="LONG",
        entry_price=50000.0,
        sl_price=49500.0,
        tp1_price=50500.0,
        tp2_price=51000.0,
        sl_distance=500.0,
        atr=400.0,
        rsi=45.0,
        qty_btc=0.1,
        notional_usd=5000.0,
        risk_usd=250.0,
        candle_ts=1000000,
    )


@pytest.fixture
def sample_scalp_position() -> ScalpPosition:
    """Sample scalp position for testing."""
    return ScalpPosition(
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
    )


@pytest.fixture
def sample_polymarket_trade() -> SimulatedTrade:
    """Sample Polymarket trade for testing."""
    return SimulatedTrade(
        condition_id="0x123abc",
        gamma_id="12345",
        question="Will Bitcoin be above $50k by Dec 31?",
        side="BUY_YES",
        token_id="0xabc123",
        fill_price=0.65,
        stake=100.0,
        shares=100.0 / 0.65,
        est_prob=0.70,
        edge=0.05,
        status="open",
    )
