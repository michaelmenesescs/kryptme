"""Tests for the technical analysis module."""

import numpy as np
import pandas as pd
import pytest

from scanner.analysis.technical import (
    analyze,
    compute_adx,
    compute_macd,
    compute_rsi,
    detect_macd_crossover,
    detect_rsi_divergence,
    find_support_resistance,
)


def _make_ohlcv(closes: list[float], spread: float = 0.02) -> pd.DataFrame:
    """Helper to build an OHLCV DataFrame from a list of close prices."""
    n = len(closes)
    df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=n, freq="D"),
            "open": [c * (1 - spread / 2) for c in closes],
            "high": [c * (1 + spread) for c in closes],
            "low": [c * (1 - spread) for c in closes],
            "close": closes,
            "volume": [1_000_000] * n,
        }
    )
    return df


class TestComputeRSI:
    def test_returns_series(self):
        closes = pd.Series([float(i) for i in range(50, 100)])
        rsi = compute_rsi(closes)
        assert isinstance(rsi, pd.Series)
        assert len(rsi) == len(closes)

    def test_overbought_on_steady_rise(self):
        # Steady upward price: RSI should be high
        closes = pd.Series([100 + i * 2 for i in range(50)])
        rsi = compute_rsi(closes)
        assert rsi.iloc[-1] > 70

    def test_oversold_on_steady_decline(self):
        # Steady downward price: RSI should be low
        closes = pd.Series([200 - i * 2 for i in range(50)])
        rsi = compute_rsi(closes)
        assert rsi.iloc[-1] < 30

    def test_neutral_on_flat_price(self):
        # Flat price with tiny fluctuations: RSI should be around 50
        np.random.seed(42)
        closes = pd.Series([100 + np.random.normal(0, 0.1) for _ in range(100)])
        rsi = compute_rsi(closes)
        assert 40 < rsi.iloc[-1] < 60


class TestComputeMACD:
    def test_returns_three_series(self):
        closes = pd.Series([float(i) for i in range(50, 100)])
        macd, signal, hist = compute_macd(closes)
        assert len(macd) == len(closes)
        assert len(signal) == len(closes)
        assert len(hist) == len(closes)

    def test_positive_macd_on_uptrend(self):
        closes = pd.Series([100 + i * 3 for i in range(50)])
        macd, signal, hist = compute_macd(closes)
        assert macd.iloc[-1] > 0

    def test_negative_macd_on_downtrend(self):
        closes = pd.Series([300 - i * 3 for i in range(50)])
        macd, signal, hist = compute_macd(closes)
        assert macd.iloc[-1] < 0


class TestComputeADX:
    def test_high_adx_on_strong_trend(self):
        n = 60
        closes = pd.Series([100 + i * 5 for i in range(n)], dtype=float)
        highs = closes * 1.02
        lows = closes * 0.98
        adx = compute_adx(highs, lows, closes)
        # Strong uptrend should yield high ADX
        assert adx.iloc[-1] > 20

    def test_low_adx_on_range(self):
        np.random.seed(42)
        n = 60
        closes = pd.Series([100 + np.sin(i / 3) * 2 for i in range(n)], dtype=float)
        highs = closes + 1
        lows = closes - 1
        adx = compute_adx(highs, lows, closes)
        # Ranging market should have lower ADX
        assert adx.iloc[-1] < 40


class TestDetectMACDCrossover:
    def test_bullish_crossover(self):
        macd = pd.Series([-2, -1, -0.5, 0.5, 1.0])
        signal = pd.Series([-1, -0.5, 0.0, 0.0, 0.0])
        result = detect_macd_crossover(macd, signal)
        assert result == "bullish"

    def test_bearish_crossover(self):
        macd = pd.Series([2, 1, 0.5, -0.5, -1.0])
        signal = pd.Series([1, 0.5, 0.0, 0.0, 0.0])
        result = detect_macd_crossover(macd, signal)
        assert result == "bearish"

    def test_no_crossover(self):
        macd = pd.Series([1, 2, 3, 4, 5.0])
        signal = pd.Series([0, 0, 0, 0, 0.0])
        result = detect_macd_crossover(macd, signal)
        assert result is None


class TestDetectRSIDivergence:
    def test_bullish_divergence(self):
        # Price makes lower low, RSI makes higher low
        # prior window ([-20:-10]): price low=90, RSI low=25
        # recent window ([-10:]): price low=85 (lower), RSI low=35 (higher)
        closes = pd.Series(
            [100] * 10 + [90] * 10 + [85] * 10, dtype=float
        )
        rsi = pd.Series(
            [50] * 10 + [25] * 10 + [35] * 10, dtype=float
        )
        result = detect_rsi_divergence(closes, rsi, lookback=10)
        assert result == "bullish"

    def test_no_divergence_on_flat(self):
        closes = pd.Series([100.0] * 40)
        rsi = pd.Series([50.0] * 40)
        result = detect_rsi_divergence(closes, rsi)
        assert result is None


class TestFindSupportResistance:
    def test_finds_levels(self):
        closes = pd.Series([100, 105, 95, 110, 90, 108, 92, 105, 95, 100.0] * 3)
        support, resistance = find_support_resistance(closes)
        assert support is not None
        assert resistance is not None
        assert support < resistance

    def test_insufficient_data(self):
        closes = pd.Series([100.0, 101.0])
        support, resistance = find_support_resistance(closes)
        assert support is None
        assert resistance is None


class TestAnalyze:
    def test_full_analysis_uptrend(self):
        closes = [100 + i * 2 + np.random.normal(0, 1) for i in range(60)]
        ohlcv = _make_ohlcv(closes)
        signals = analyze("test-coin", ohlcv)

        assert signals.coin_id == "test-coin"
        assert signals.rsi_14 is not None
        assert signals.macd_line is not None
        assert signals.adx is not None
        assert signals.support_level is not None
        assert signals.resistance_level is not None

    def test_empty_dataframe(self):
        ohlcv = pd.DataFrame(
            columns=["timestamp", "open", "high", "low", "close", "volume"]
        )
        signals = analyze("empty-coin", ohlcv)
        assert signals.rsi_14 is None
        assert signals.macd_line is None

    def test_too_few_rows(self):
        ohlcv = _make_ohlcv([100, 101, 102])
        signals = analyze("short-coin", ohlcv)
        assert signals.rsi_14 is None
