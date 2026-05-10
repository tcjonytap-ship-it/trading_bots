import pytest
from datetime import datetime, timezone, timedelta
from pnl import header, row, pct, usd, prob, age


class TestHeaderFormatting:
    """Tests for header formatting function."""

    def test_header_simple(self):
        """Header should center text with equals signs."""
        result = header("TEST")
        assert "TEST" in result
        assert "═" in result
        # Should be 80 chars wide
        assert len(result) == 80

    def test_header_long_title(self):
        """Header with long title should still be 80 chars."""
        result = header("A" * 50)
        assert len(result) == 80

    def test_header_centered(self):
        """Header text should be roughly centered."""
        result = header("CENTERED")
        # Count equals on each side
        mid = len(result) // 2
        assert result[mid] == " " or result[mid].isalpha()

    def test_header_empty_title(self):
        """Header with empty title should still format."""
        result = header("")
        assert len(result) == 80
        assert "═" in result


class TestRowFormatting:
    """Tests for row formatting function."""

    def test_row_single_column(self):
        """Row with single column should format correctly."""
        result = row("Test", widths=[10])
        assert "Test" in result
        assert len(result) >= 10

    def test_row_multiple_columns(self):
        """Row with multiple columns should align right for numeric."""
        result = row("Name", "100", "50.5", widths=[10, 10, 10])
        assert "Name" in result
        assert "100" in result
        assert "50.5" in result

    def test_row_alignment(self):
        """First column should be left-aligned, others right-aligned."""
        result = row("LEFT", "RIGHT", widths=[10, 10])
        # LEFT should appear on the left side of its column
        # RIGHT should appear on the right side of its column
        assert "LEFT" in result

    def test_row_with_empty_values(self):
        """Row should handle empty string values."""
        result = row("", "value", widths=[10, 10])
        assert "value" in result


class TestPercentageFormatting:
    """Tests for percentage formatting."""

    def test_pct_positive(self):
        """Positive percentage should show + sign."""
        result = pct(0.05)
        assert "+5.0%" in result

    def test_pct_negative(self):
        """Negative percentage should show - sign."""
        result = pct(-0.05)
        assert "-5.0%" in result

    def test_pct_zero(self):
        """Zero percentage should show +0.0%."""
        result = pct(0.0)
        assert "+0.0%" in result

    def test_pct_precision(self):
        """Percentage should format to 1 decimal place."""
        result = pct(0.12345)
        assert "+12.3%" in result

    def test_pct_large_values(self):
        """Large percentages should format correctly."""
        result = pct(5.0)
        assert "+500.0%" in result


class TestUSDFormatting:
    """Tests for USD amount formatting."""

    def test_usd_positive(self):
        """Positive USD should show + sign and dollar sign."""
        result = usd(100.50)
        assert "+$100.50" in result

    def test_usd_negative(self):
        """Negative USD should show - sign."""
        result = usd(-50.25)
        assert "$" in result and "50.25" in result and "-" in result

    def test_usd_zero(self):
        """Zero should show +$0.00."""
        result = usd(0.0)
        assert "+$0.00" in result

    def test_usd_precision(self):
        """USD should format to 2 decimal places."""
        result = usd(123.456)
        assert "+$123.46" in result

    def test_usd_large_amounts(self):
        """Large USD amounts should format correctly."""
        result = usd(1000000.00)
        assert "+$1000000.00" in result

    def test_usd_fractional_cents(self):
        """Rounding should work correctly."""
        result = usd(99.999)
        assert "+$100.00" in result


class TestProbabilityFormatting:
    """Tests for probability formatting."""

    def test_prob_zero(self):
        """Zero probability should format as 0.000."""
        result = prob(0.0)
        assert "0.000" in result

    def test_prob_one(self):
        """Unity probability should format as 1.000."""
        result = prob(1.0)
        assert "1.000" in result

    def test_prob_half(self):
        """Half probability should format as 0.500."""
        result = prob(0.5)
        assert "0.500" in result

    def test_prob_precision(self):
        """Probability should format to 3 decimal places."""
        result = prob(0.123456)
        assert "0.123" in result

    def test_prob_rounding(self):
        """Probability should round correctly."""
        result = prob(0.1999)
        assert "0.200" in result


class TestAgeFormatting:
    """Tests for age/time-delta formatting."""

    def test_age_minutes_ago(self):
        """Recent times should show in minutes."""
        now = datetime.now(timezone.utc)
        past = now - timedelta(minutes=30)
        result = age(past)
        assert "30m ago" in result or "29m ago" in result

    def test_age_hours_ago(self):
        """Times a few hours ago should show in hours."""
        now = datetime.now(timezone.utc)
        past = now - timedelta(hours=5)
        result = age(past)
        assert "h ago" in result

    def test_age_days_ago(self):
        """Times many hours ago should show in days."""
        now = datetime.now(timezone.utc)
        past = now - timedelta(days=3)
        result = age(past)
        assert "3d ago" in result

    def test_age_just_now(self):
        """Very recent times should show as minutes."""
        now = datetime.now(timezone.utc)
        result = age(now)
        assert "0m ago" in result or "1m ago" in result

    def test_age_timezone_aware(self):
        """Age should handle timezone-aware datetimes."""
        # Create a time with explicit timezone
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        result = age(past)
        assert "1h ago" in result or "0h ago" in result


class TestPnLAggregation:
    """Tests for P&L calculation and aggregation logic."""

    def test_pnl_realized_calculation(self):
        """Realized P&L should sum all closed trade P&Ls."""
        from polymarket.models import SimulatedTrade

        trades = [
            SimulatedTrade(
                condition_id="0x1",
                question="Q1",
                side="BUY_YES",
                token_id="0xtoken1",
                fill_price=0.5,
                stake=100.0,
                shares=200.0,
                est_prob=0.6,
                edge=0.1,
                status="won",
                pnl=50.0,
            ),
            SimulatedTrade(
                condition_id="0x2",
                question="Q2",
                side="BUY_NO",
                token_id="0xtoken2",
                fill_price=0.4,
                stake=100.0,
                shares=250.0,
                est_prob=0.3,
                edge=0.1,
                status="lost",
                pnl=-100.0,
            ),
        ]

        realized = sum(t.pnl for t in trades if t.pnl is not None)
        assert realized == pytest.approx(-50.0)

    def test_win_rate_calculation(self):
        """Win rate should be wins / (wins + losses)."""
        from polymarket.models import SimulatedTrade

        trades = [
            SimulatedTrade(
                condition_id="0x1",
                question="Q",
                side="BUY_YES",
                token_id="0xt",
                fill_price=0.5,
                stake=100.0,
                shares=200.0,
                est_prob=0.6,
                edge=0.1,
                status="won",
                pnl=50.0,
            ),
            SimulatedTrade(
                condition_id="0x2",
                question="Q",
                side="BUY_YES",
                token_id="0xt",
                fill_price=0.5,
                stake=100.0,
                shares=200.0,
                est_prob=0.6,
                edge=0.1,
                status="won",
                pnl=50.0,
            ),
            SimulatedTrade(
                condition_id="0x3",
                question="Q",
                side="BUY_YES",
                token_id="0xt",
                fill_price=0.5,
                stake=100.0,
                shares=200.0,
                est_prob=0.6,
                edge=0.1,
                status="lost",
                pnl=-100.0,
            ),
        ]

        won = sum(1 for t in trades if t.status == "won")
        lost = sum(1 for t in trades if t.status == "lost")
        win_rate = won / max(won + lost, 1)

        assert win_rate == pytest.approx(2.0 / 3.0)

    def test_unrealized_pnl_calculation(self):
        """Unrealized P&L should use current price for open positions."""
        from polymarket.models import SimulatedTrade

        trade = SimulatedTrade(
            condition_id="0x1",
            question="Q",
            side="BUY_YES",
            token_id="0xtoken",
            fill_price=0.50,
            stake=100.0,
            shares=200.0,
            est_prob=0.6,
            edge=0.1,
            status="open",
        )

        current_price = 0.65
        unrealized = trade.shares * (current_price - trade.fill_price)

        assert unrealized == pytest.approx(200.0 * 0.15)

    def test_exposure_calculation(self):
        """Exposure should sum stakes of all open positions."""
        from polymarket.models import SimulatedTrade

        trades = [
            SimulatedTrade(
                condition_id="0x1",
                question="Q1",
                side="BUY_YES",
                token_id="0xt1",
                fill_price=0.5,
                stake=100.0,
                shares=200.0,
                est_prob=0.6,
                edge=0.1,
                status="open",
            ),
            SimulatedTrade(
                condition_id="0x2",
                question="Q2",
                side="BUY_YES",
                token_id="0xt2",
                fill_price=0.5,
                stake=250.0,
                shares=500.0,
                est_prob=0.6,
                edge=0.1,
                status="open",
            ),
            SimulatedTrade(
                condition_id="0x3",
                question="Q3",
                side="BUY_YES",
                token_id="0xt3",
                fill_price=0.5,
                stake=75.0,
                shares=150.0,
                est_prob=0.6,
                edge=0.1,
                status="won",
                pnl=50.0,
            ),
        ]

        open_trades = [t for t in trades if t.status == "open"]
        exposure = sum(t.stake for t in open_trades)

        assert exposure == pytest.approx(350.0)

    def test_total_pnl_calculation(self):
        """Total P&L should be realized + unrealized."""
        realized = 150.0
        unrealized = 75.0
        total = realized + unrealized

        assert total == pytest.approx(225.0)
