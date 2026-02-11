"""Tests for the liquidity module."""

import pandas as pd

from scanner.analysis.liquidity import (
    assess_liquidity,
    compute_volume_consistency,
    estimate_slippage,
    passes_volume_filter,
)
from scanner.data.models import CoinMarketData


def _make_coin(volume: float = 50_000_000) -> CoinMarketData:
    return CoinMarketData(
        id="test",
        symbol="TEST",
        name="Test",
        current_price=100.0,
        market_cap=1_000_000_000,
        total_volume=volume,
        price_change_24h=0.0,
        price_change_percentage_24h=0.0,
    )


class TestPassesVolumeFilter:
    def test_high_volume_passes(self):
        assert passes_volume_filter(_make_coin(10_000_000)) is True

    def test_low_volume_fails(self):
        assert passes_volume_filter(_make_coin(100_000)) is False

    def test_exact_threshold_passes(self):
        assert passes_volume_filter(_make_coin(500_000)) is True


class TestEstimateSlippage:
    def test_high_volume_low_slippage(self):
        coin = _make_coin(100_000_000)
        slippage = estimate_slippage(coin, 10_000)
        assert slippage < 0.1

    def test_low_volume_high_slippage(self):
        coin = _make_coin(50_000)
        slippage = estimate_slippage(coin, 10_000)
        assert slippage > 1.0

    def test_zero_volume(self):
        coin = _make_coin(0)
        slippage = estimate_slippage(coin, 10_000)
        assert slippage == 100.0


class TestVolumeConsistency:
    def test_consistent_volume(self):
        volumes = pd.Series([1_000_000.0] * 30)
        consistency = compute_volume_consistency(volumes)
        assert consistency == 1.0

    def test_inconsistent_volume(self):
        volumes = pd.Series([1_000_000.0] * 29 + [100.0])
        consistency = compute_volume_consistency(volumes)
        assert consistency < 0.01

    def test_insufficient_data(self):
        volumes = pd.Series([1_000_000.0] * 5)
        consistency = compute_volume_consistency(volumes)
        assert consistency == 0.0


class TestAssessLiquidity:
    def test_full_assessment_liquid_coin(self):
        coin = _make_coin(50_000_000)
        result = assess_liquidity(coin)
        assert result["passes_filter"] is True
        assert result["slippage_10k"] < 0.1
        assert len(result["warnings"]) == 0

    def test_illiquid_coin_has_warnings(self):
        coin = _make_coin(100_000)
        result = assess_liquidity(coin)
        assert result["passes_filter"] is False
        assert len(result["warnings"]) > 0

    def test_with_ohlcv_volume_data(self):
        coin = _make_coin(50_000_000)
        ohlcv = pd.DataFrame(
            {
                "volume": [50_000_000.0] * 30,
                "close": [100.0] * 30,
            }
        )
        result = assess_liquidity(coin, ohlcv)
        assert result["volume_consistency"] > 0
