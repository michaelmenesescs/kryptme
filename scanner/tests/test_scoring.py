"""Tests for the scoring module."""

import pandas as pd
import pytest

from scanner.data.models import (
    CoinMarketData,
    Direction,
    FundamentalSignals,
    Opportunity,
    RiskLevel,
    TechnicalSignals,
    WatchlistItem,
)
from scanner.scoring.scorer import (
    identify_watchlist_item,
    rank_opportunities,
    score_opportunity,
)


def _make_coin(**kwargs) -> CoinMarketData:
    defaults = dict(
        id="test-coin",
        symbol="TEST",
        name="Test Coin",
        current_price=100.0,
        market_cap=1_000_000_000,
        total_volume=50_000_000,
        price_change_24h=2.0,
        price_change_percentage_24h=2.0,
    )
    defaults.update(kwargs)
    return CoinMarketData(**defaults)


def _make_ohlcv(n: int = 60, base_price: float = 100.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=n, freq="D"),
            "open": [base_price] * n,
            "high": [base_price * 1.02] * n,
            "low": [base_price * 0.98] * n,
            "close": [base_price] * n,
            "volume": [50_000_000] * n,
        }
    )


class TestScoreOpportunity:
    def test_no_patterns_returns_none(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test-coin")
        fund = FundamentalSignals(coin_id="test-coin")
        ohlcv = _make_ohlcv()

        result = score_opportunity(coin, tech, fund, [], ohlcv)
        assert result is None

    def test_strong_pattern_creates_opportunity(self):
        coin = _make_coin()
        tech = TechnicalSignals(
            coin_id="test-coin",
            rsi_14=35.0,
            macd_crossover="bullish",
            volume_spike=True,
            support_level=95.0,
            resistance_level=110.0,
        )
        fund = FundamentalSignals(
            coin_id="test-coin",
            dev_activity_score=7.0,
            volume_adequate=True,
        )
        ohlcv = _make_ohlcv()
        patterns = [
            {
                "pattern": "oversold_bounce",
                "direction": "LONG",
                "description": "RSI oversold with divergence",
                "strength": 7,
            }
        ]

        result = score_opportunity(coin, tech, fund, patterns, ohlcv)
        assert result is not None
        assert isinstance(result, Opportunity)
        assert result.direction == Direction.LONG
        assert result.conviction_score >= 7
        assert result.entry_price == 100.0
        assert result.target_price > result.entry_price
        assert result.stop_loss < result.entry_price

    def test_low_strength_below_threshold(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test-coin")
        fund = FundamentalSignals(coin_id="test-coin", volume_adequate=False)
        ohlcv = _make_ohlcv()
        patterns = [
            {
                "pattern": "weak",
                "direction": "LONG",
                "description": "Weak signal",
                "strength": 3,
            }
        ]

        # strength 3, minus 2 for low liquidity = 1, below threshold of 4
        result = score_opportunity(coin, tech, fund, patterns, ohlcv)
        assert result is None

    def test_short_opportunity(self):
        coin = _make_coin()
        tech = TechnicalSignals(
            coin_id="test-coin",
            rsi_14=75.0,
            macd_crossover="bearish",
        )
        fund = FundamentalSignals(
            coin_id="test-coin",
            is_dev_dead=True,
            days_since_last_commit=200,
            volume_adequate=True,
        )
        ohlcv = _make_ohlcv()
        patterns = [
            {
                "pattern": "zombie_pump",
                "direction": "SHORT",
                "description": "Dead project pump",
                "strength": 7,
            }
        ]

        result = score_opportunity(coin, tech, fund, patterns, ohlcv)
        assert result is not None
        assert result.direction == Direction.SHORT
        assert result.target_price < result.entry_price
        assert result.stop_loss > result.entry_price


class TestIdentifyWatchlistItem:
    def test_near_oversold(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test-coin", rsi_14=32.0)
        fund = FundamentalSignals(coin_id="test-coin")

        result = identify_watchlist_item(coin, tech, fund)
        assert result is not None
        assert isinstance(result, WatchlistItem)
        assert "oversold" in result.reason.lower()

    def test_no_signals_returns_none(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test-coin", rsi_14=50.0)
        fund = FundamentalSignals(coin_id="test-coin")

        result = identify_watchlist_item(coin, tech, fund)
        assert result is None

    def test_dev_slowing(self):
        coin = _make_coin()
        tech = TechnicalSignals(coin_id="test-coin")
        fund = FundamentalSignals(
            coin_id="test-coin", days_since_last_commit=100
        )

        result = identify_watchlist_item(coin, tech, fund)
        assert result is not None
        assert "dev" in result.reason.lower()


class TestRankOpportunities:
    def test_ranks_by_conviction_desc(self):
        opps = [
            Opportunity(
                coin_id="a", symbol="A", name="A",
                direction=Direction.LONG, conviction_score=5,
                risk_level=RiskLevel.LOW, time_horizon="Swing",
                entry_price=100, target_price=120, stop_loss=90,
                daily_volume_usd=1_000_000,
            ),
            Opportunity(
                coin_id="b", symbol="B", name="B",
                direction=Direction.LONG, conviction_score=9,
                risk_level=RiskLevel.LOW, time_horizon="Swing",
                entry_price=100, target_price=120, stop_loss=90,
                daily_volume_usd=500_000,
            ),
            Opportunity(
                coin_id="c", symbol="C", name="C",
                direction=Direction.LONG, conviction_score=7,
                risk_level=RiskLevel.LOW, time_horizon="Swing",
                entry_price=100, target_price=120, stop_loss=90,
                daily_volume_usd=2_000_000,
            ),
        ]

        ranked = rank_opportunities(opps)
        assert ranked[0].coin_id == "b"
        assert ranked[1].coin_id == "c"
        assert ranked[2].coin_id == "a"

    def test_ties_broken_by_volume(self):
        opps = [
            Opportunity(
                coin_id="a", symbol="A", name="A",
                direction=Direction.LONG, conviction_score=7,
                risk_level=RiskLevel.LOW, time_horizon="Swing",
                entry_price=100, target_price=120, stop_loss=90,
                daily_volume_usd=1_000_000,
            ),
            Opportunity(
                coin_id="b", symbol="B", name="B",
                direction=Direction.LONG, conviction_score=7,
                risk_level=RiskLevel.LOW, time_horizon="Swing",
                entry_price=100, target_price=120, stop_loss=90,
                daily_volume_usd=5_000_000,
            ),
        ]

        ranked = rank_opportunities(opps)
        assert ranked[0].coin_id == "b"  # higher volume wins the tie
