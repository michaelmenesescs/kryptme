"""Tests for the pattern recognition module."""

import numpy as np
import pandas as pd
import pytest

from scanner.analysis.patterns import (
    detect_accumulation,
    detect_breakout_setup,
    detect_failed_rally,
    detect_oversold_bounce,
    detect_zombie_pump,
    scan_all_patterns,
)
from scanner.data.models import CoinMarketData, FundamentalSignals, TechnicalSignals


def _make_coin(**kwargs) -> CoinMarketData:
    defaults = dict(
        id="test",
        symbol="TEST",
        name="Test",
        current_price=100.0,
        market_cap=1_000_000_000,
        total_volume=50_000_000,
        price_change_24h=0.0,
        price_change_percentage_24h=0.0,
    )
    defaults.update(kwargs)
    return CoinMarketData(**defaults)


def _make_ohlcv(
    n: int = 60,
    close_values: list[float] | None = None,
    volume_values: list[float] | None = None,
) -> pd.DataFrame:
    if close_values is None:
        close_values = [100.0] * n
    if volume_values is None:
        volume_values = [1_000_000.0] * n
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=n, freq="D"),
            "open": close_values,
            "high": [c * 1.02 for c in close_values],
            "low": [c * 0.98 for c in close_values],
            "close": close_values,
            "volume": volume_values,
        }
    )


class TestDetectZombiePump:
    def test_detects_dead_project_pump(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test", volume_spike=True)
        fund = FundamentalSignals(
            coin_id="test", is_dev_dead=True, days_since_last_commit=300
        )
        # Price jumps from 80 to 120 in last 7 days
        closes = [80.0] * 53 + [85, 90, 100, 105, 110, 115, 120]
        ohlcv = _make_ohlcv(close_values=closes)

        result = detect_zombie_pump(coin, tech, fund, ohlcv)
        assert result is not None
        assert result["direction"] == "SHORT"
        assert "zombie_pump" in result["pattern"]

    def test_no_detection_with_active_dev(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test", volume_spike=True)
        fund = FundamentalSignals(coin_id="test", is_dev_dead=False)
        ohlcv = _make_ohlcv()

        result = detect_zombie_pump(coin, tech, fund, ohlcv)
        assert result is None


class TestDetectOversoldBounce:
    def test_detects_oversold_with_good_fundamentals(self):
        coin = _make_coin()
        tech = TechnicalSignals(
            coin_id="test",
            rsi_14=25.0,
            rsi_divergence="bullish",
        )
        fund = FundamentalSignals(
            coin_id="test", dev_activity_score=7.0
        )

        result = detect_oversold_bounce(coin, tech, fund)
        assert result is not None
        assert result["direction"] == "LONG"

    def test_no_detection_weak_fundamentals(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test", rsi_14=25.0)
        fund = FundamentalSignals(coin_id="test", dev_activity_score=2.0)

        result = detect_oversold_bounce(coin, tech, fund)
        assert result is None

    def test_no_detection_rsi_not_oversold(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test", rsi_14=45.0)
        fund = FundamentalSignals(coin_id="test", dev_activity_score=8.0)

        result = detect_oversold_bounce(coin, tech, fund)
        assert result is None


class TestDetectBreakoutSetup:
    def test_detects_consolidation_with_volume(self):
        coin = _make_coin()
        tech = TechnicalSignals(
            coin_id="test",
            volume_ratio=1.5,
            macd_crossover="bullish",
            rsi_14=45.0,
        )
        fund = FundamentalSignals(coin_id="test", dev_activity_score=5.0)

        # Wide range in [-28:-14], tight range in [-14:]
        # Need 30+ data points total, with clear range contraction
        wide_part = [100 + 10 * ((-1) ** i) for i in range(16)]  # swings 90-110
        tight_part = [100 + 0.5 * ((-1) ** i) for i in range(14)]  # barely moves
        closes = wide_part + tight_part
        ohlcv = _make_ohlcv(n=30, close_values=closes)

        result = detect_breakout_setup(coin, tech, fund, ohlcv)
        assert result is not None
        assert result["direction"] == "LONG"

    def test_no_detection_insufficient_data(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test", volume_ratio=1.5)
        fund = FundamentalSignals(coin_id="test", dev_activity_score=5.0)
        ohlcv = _make_ohlcv(n=10)

        result = detect_breakout_setup(coin, tech, fund, ohlcv)
        assert result is None


class TestDetectFailedRally:
    def test_detects_lower_highs_declining_volume(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test", rsi_14=72.0)
        fund = FundamentalSignals(
            coin_id="test",
            dev_activity_score=1.0,
            is_dev_dead=True,
            days_since_last_commit=250,
        )

        # Need 30+ data points.
        # [-28:-14] (indices 2-15) should have higher high than [-14:] (indices 16-29)
        # [-14:-7] volume should be higher than [-7:] volume
        # Period 2 high ([-28:-14]): peak at 120
        # Period 1 high ([-14:]): peak at 110 (lower high)
        closes = (
            [100.0, 100.0]  # padding (indices 0-1)
            + [115, 120, 118, 112, 108, 105, 103, 100, 98, 96, 95, 94, 93, 92]  # period 2
            + [105, 110, 108, 104, 100, 98, 96, 94, 92, 90, 88, 87, 86, 85]  # period 1
        )
        # Declining volume: recent 7 < prior 7 * 0.8
        volumes = (
            [1_000_000.0] * 2
            + [1_000_000.0] * 14
            + [1_000_000.0] * 7  # [-14:-7]
            + [500_000.0] * 7  # [-7:]
        )

        ohlcv = _make_ohlcv(n=30, close_values=closes, volume_values=volumes)

        result = detect_failed_rally(coin, tech, fund, ohlcv)
        assert result is not None
        assert result["direction"] == "SHORT"


class TestScanAllPatterns:
    def test_returns_list(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test")
        fund = FundamentalSignals(coin_id="test")
        ohlcv = _make_ohlcv()

        results = scan_all_patterns(coin, tech, fund, ohlcv)
        assert isinstance(results, list)
