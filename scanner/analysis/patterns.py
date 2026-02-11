"""
Pattern recognition module.

Identifies specific trading patterns from technical and fundamental data:
  - Dead coin pump (zombie pump)
  - Accumulation / distribution phases
  - Breakout setups with volume confirmation
  - Failed rallies on declining projects
"""

import logging
from typing import Optional

import numpy as np
import pandas as pd

from scanner import config
from scanner.data.models import (
    CoinMarketData,
    FundamentalSignals,
    TechnicalSignals,
)

logger = logging.getLogger(__name__)


def detect_zombie_pump(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
    ohlcv: pd.DataFrame,
) -> Optional[dict]:
    """
    Detect dead coin pump pattern.

    Criteria:
      - Dev is dead (no commits > 180 days)
      - Sudden price increase (>20% in recent period)
      - Volume spike
    """
    if not fundamental.is_dev_dead:
        return None

    if ohlcv.empty or len(ohlcv) < 7:
        return None

    closes = ohlcv["close"].astype(float)
    recent_return = (closes.iloc[-1] / closes.iloc[-7] - 1) * 100

    if recent_return > 20 and technical.volume_spike:
        return {
            "pattern": "zombie_pump",
            "direction": "SHORT",
            "description": (
                f"Dead project ({fundamental.days_since_last_commit}d since last commit) "
                f"with {recent_return:.1f}% price surge and volume spike"
            ),
            "strength": min(
                10,
                int(recent_return / 10)
                + (3 if technical.volume_spike else 0)
                + (2 if fundamental.days_since_last_commit and fundamental.days_since_last_commit > 365 else 0),
            ),
        }

    return None


def detect_breakout_setup(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
    ohlcv: pd.DataFrame,
) -> Optional[dict]:
    """
    Detect breakout candidate.

    Criteria:
      - Price consolidating (low volatility / narrow range)
      - Volume increasing
      - Dev activity present (not a dead project)
    """
    if ohlcv.empty or len(ohlcv) < 30:
        return None

    closes = ohlcv["close"].astype(float)

    # Check for consolidation: last 14 days range vs prior 14 days range
    recent_range = (closes.iloc[-14:].max() - closes.iloc[-14:].min()) / closes.iloc[-14:].mean()
    prior_range = (closes.iloc[-28:-14].max() - closes.iloc[-28:-14].min()) / closes.iloc[-28:-14].mean()

    is_consolidating = recent_range < prior_range * 0.6  # range tightening

    has_volume = technical.volume_ratio is not None and technical.volume_ratio > 1.3
    has_dev = fundamental.dev_activity_score >= 3.0

    if is_consolidating and has_volume:
        strength = 5
        signals = ["consolidation", "volume increase"]
        if has_dev:
            strength += 2
            signals.append("active development")
        if technical.macd_crossover == "bullish":
            strength += 2
            signals.append("MACD bullish crossover")
        if technical.rsi_14 and technical.rsi_14 < 50:
            strength += 1
            signals.append("RSI not overbought")

        return {
            "pattern": "breakout_setup",
            "direction": "LONG",
            "description": f"Breakout candidate: {', '.join(signals)}",
            "strength": min(strength, 10),
        }

    return None


def detect_oversold_bounce(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
) -> Optional[dict]:
    """
    Detect oversold bounce opportunity.

    Criteria:
      - RSI < 30 (oversold)
      - Fundamentally sound (dev activity score >= 4)
      - Ideally bullish RSI divergence
    """
    if technical.rsi_14 is None or technical.rsi_14 >= config.RSI_OVERSOLD:
        return None

    if fundamental.dev_activity_score < 4.0:
        return None

    strength = 5
    signals = [f"RSI oversold ({technical.rsi_14:.0f})"]

    if technical.rsi_divergence == "bullish":
        strength += 3
        signals.append("bullish RSI divergence")
    if fundamental.dev_activity_score >= 7:
        strength += 1
        signals.append("strong dev activity")
    if technical.macd_crossover == "bullish":
        strength += 1
        signals.append("MACD bullish crossover")

    return {
        "pattern": "oversold_bounce",
        "direction": "LONG",
        "description": f"Oversold bounce: {', '.join(signals)}",
        "strength": min(strength, 10),
    }


def detect_failed_rally(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
    ohlcv: pd.DataFrame,
) -> Optional[dict]:
    """
    Detect failed rally on a declining project.

    Criteria:
      - Price making lower highs
      - Declining volume
      - Weak or dead development
    """
    if ohlcv.empty or len(ohlcv) < 30:
        return None

    closes = ohlcv["close"].astype(float)
    highs = ohlcv["high"].astype(float)

    # Check for lower highs: compare last 2 swing highs
    period1_high = highs.iloc[-14:].max()
    period2_high = highs.iloc[-28:-14].max()
    lower_highs = period1_high < period2_high

    # Declining volume
    volumes = ohlcv["volume"].astype(float)
    recent_vol_avg = volumes.iloc[-7:].mean()
    prior_vol_avg = volumes.iloc[-14:-7].mean()
    declining_volume = recent_vol_avg < prior_vol_avg * 0.8

    weak_dev = fundamental.dev_activity_score < 3.0

    if lower_highs and declining_volume and weak_dev:
        strength = 5
        signals = ["lower highs", "declining volume"]

        if fundamental.is_dev_dead:
            strength += 2
            signals.append(f"no dev activity ({fundamental.days_since_last_commit}d)")
        else:
            signals.append("weak dev activity")

        if technical.rsi_14 and technical.rsi_14 > config.RSI_OVERBOUGHT:
            strength += 1
            signals.append("overbought RSI")
        if technical.macd_crossover == "bearish":
            strength += 1
            signals.append("MACD bearish crossover")
        if technical.rsi_divergence == "bearish":
            strength += 1
            signals.append("bearish RSI divergence")

        return {
            "pattern": "failed_rally",
            "direction": "SHORT",
            "description": f"Failed rally: {', '.join(signals)}",
            "strength": min(strength, 10),
        }

    return None


def detect_accumulation(
    technical: TechnicalSignals,
    ohlcv: pd.DataFrame,
) -> Optional[dict]:
    """
    Detect accumulation phase.

    Criteria:
      - Price in a range (sideways trend)
      - Gradually increasing volume
      - RSI climbing from low levels
    """
    if ohlcv.empty or len(ohlcv) < 30:
        return None

    if technical.trend_direction != "sideways":
        return None

    volumes = ohlcv["volume"].astype(float)
    if len(volumes) < 30:
        return None

    # Check for gradually increasing volume
    vol_first_half = volumes.iloc[-30:-15].mean()
    vol_second_half = volumes.iloc[-15:].mean()
    volume_increasing = vol_second_half > vol_first_half * 1.2

    # RSI in neutral-to-low range and climbing
    rsi_ok = (
        technical.rsi_14 is not None
        and 35 <= technical.rsi_14 <= 55
    )

    if volume_increasing and rsi_ok:
        return {
            "pattern": "accumulation",
            "direction": "LONG",
            "description": (
                f"Accumulation phase: sideways price with rising volume, "
                f"RSI at {technical.rsi_14:.0f}"
            ),
            "strength": 5,
        }

    return None


def scan_all_patterns(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
    ohlcv: pd.DataFrame,
) -> list[dict]:
    """Run all pattern detectors and return list of detected patterns."""
    patterns = []

    detectors = [
        lambda: detect_zombie_pump(coin, technical, fundamental, ohlcv),
        lambda: detect_breakout_setup(coin, technical, fundamental, ohlcv),
        lambda: detect_oversold_bounce(coin, technical, fundamental),
        lambda: detect_failed_rally(coin, technical, fundamental, ohlcv),
        lambda: detect_accumulation(technical, ohlcv),
    ]

    for detector in detectors:
        try:
            result = detector()
            if result is not None:
                patterns.append(result)
        except Exception as e:
            logger.warning("Pattern detector error: %s", e)

    return patterns
