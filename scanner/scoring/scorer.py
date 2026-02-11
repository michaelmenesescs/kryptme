"""
Opportunity scoring and classification system.

Takes technical signals, fundamental signals, pattern detections,
and liquidity data to produce scored Opportunity objects with
entry/target/stop levels.
"""

import logging
from typing import Optional

import pandas as pd

from scanner import config
from scanner.data.models import (
    CoinMarketData,
    Direction,
    FundamentalSignals,
    Opportunity,
    RiskLevel,
    TimeHorizon,
    TechnicalSignals,
    WatchlistItem,
)

logger = logging.getLogger(__name__)


def _compute_entry_target_stop(
    coin: CoinMarketData,
    direction: Direction,
    technical: TechnicalSignals,
    ohlcv: pd.DataFrame,
) -> tuple[float, float, float]:
    """
    Compute entry, target, and stop-loss prices.

    Uses support/resistance levels and ATR-based stops.
    """
    price = coin.current_price

    if ohlcv.empty or len(ohlcv) < 14:
        # Fallback: simple percentage-based levels
        if direction == Direction.LONG:
            return price, round(price * 1.15, 8), round(price * 0.93, 8)
        else:
            return price, round(price * 0.85, 8), round(price * 1.07, 8)

    # Compute ATR for volatility-based stops
    highs = ohlcv["high"].astype(float)
    lows = ohlcv["low"].astype(float)
    closes = ohlcv["close"].astype(float)

    tr = pd.concat(
        [
            highs - lows,
            (highs - closes.shift()).abs(),
            (lows - closes.shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)

    atr_14 = tr.iloc[-14:].mean()
    atr_pct = atr_14 / price if price > 0 else 0.05

    if direction == Direction.LONG:
        entry = price
        stop = round(price * (1 - 2 * atr_pct), 8)
        # Target at 3x risk (R:R = 3:1)
        risk = entry - stop
        target = round(entry + 3 * risk, 8)

        # Clamp target to resistance if known and closer
        if technical.resistance_level and technical.resistance_level < target:
            target = round(technical.resistance_level, 8)

        # Ensure stop uses support if known
        if technical.support_level and technical.support_level < entry:
            stop = round(technical.support_level * 0.97, 8)
            risk = entry - stop
            target = round(entry + 3 * risk, 8)
    else:
        entry = price
        stop = round(price * (1 + 2 * atr_pct), 8)
        risk = stop - entry
        target = round(entry - 3 * risk, 8)

        if technical.support_level and technical.support_level > target:
            target = round(technical.support_level, 8)

        if technical.resistance_level and technical.resistance_level > entry:
            stop = round(technical.resistance_level * 1.03, 8)
            risk = stop - entry
            target = round(entry - 3 * risk, 8)

    # Ensure target is positive
    target = max(target, 0.00000001)

    return entry, target, stop


def _assess_risk(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    ohlcv: pd.DataFrame,
) -> RiskLevel:
    """Assess risk level based on liquidity and volatility."""
    # Volume check
    if coin.total_volume < config.MIN_DAILY_VOLUME_USD:
        return RiskLevel.HIGH

    if coin.total_volume < config.MIN_DAILY_VOLUME_USD * 5:
        vol_risk = "medium"
    else:
        vol_risk = "low"

    # Volatility check via ATR
    if ohlcv.empty or len(ohlcv) < 14:
        return RiskLevel.MEDIUM

    closes = ohlcv["close"].astype(float)
    highs = ohlcv["high"].astype(float)
    lows = ohlcv["low"].astype(float)

    tr = pd.concat(
        [
            highs - lows,
            (highs - closes.shift()).abs(),
            (lows - closes.shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)

    atr_pct = (tr.iloc[-14:].mean() / closes.iloc[-1]) if closes.iloc[-1] > 0 else 0.1

    if atr_pct > 0.08:  # >8% daily ATR
        vol_level = "high"
    elif atr_pct > 0.04:
        vol_level = "medium"
    else:
        vol_level = "low"

    # Combine
    risk_map = {
        ("low", "low"): RiskLevel.LOW,
        ("low", "medium"): RiskLevel.LOW,
        ("low", "high"): RiskLevel.MEDIUM,
        ("medium", "low"): RiskLevel.LOW,
        ("medium", "medium"): RiskLevel.MEDIUM,
        ("medium", "high"): RiskLevel.HIGH,
    }
    return risk_map.get((vol_risk, vol_level), RiskLevel.MEDIUM)


def _determine_time_horizon(patterns: list[dict]) -> TimeHorizon:
    """Determine suggested time horizon from pattern types."""
    pattern_names = {p["pattern"] for p in patterns}

    if "zombie_pump" in pattern_names:
        return TimeHorizon.SCALP  # these reverse quickly
    if "oversold_bounce" in pattern_names:
        return TimeHorizon.SWING
    if "accumulation" in pattern_names:
        return TimeHorizon.POSITION
    if "breakout_setup" in pattern_names:
        return TimeHorizon.SWING

    return TimeHorizon.SWING  # default


def score_opportunity(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
    patterns: list[dict],
    ohlcv: pd.DataFrame,
) -> Optional[Opportunity]:
    """
    Score and classify a single coin's patterns into an Opportunity.

    Returns None if no patterns were detected or score is too low.
    """
    if not patterns:
        return None

    # Use the strongest pattern as the primary signal
    best_pattern = max(patterns, key=lambda p: p["strength"])
    direction = Direction[best_pattern["direction"]]

    # Base conviction from pattern strength
    conviction = best_pattern["strength"]

    # Collect all signal descriptions
    signal_list = [best_pattern["description"]]

    # Bonus points for confirming patterns in the same direction
    for p in patterns:
        if p is not best_pattern and p["direction"] == best_pattern["direction"]:
            conviction = min(conviction + 1, 10)
            signal_list.append(p["description"])

    # Additional signal confirmations
    if direction == Direction.LONG:
        if technical.macd_crossover == "bullish" and "MACD" not in best_pattern["description"]:
            conviction = min(conviction + 1, 10)
            signal_list.append("MACD bullish crossover")
        if technical.rsi_divergence == "bullish" and "divergence" not in best_pattern["description"]:
            conviction = min(conviction + 1, 10)
            signal_list.append("Bullish RSI divergence")
        if technical.volume_spike and "volume" not in best_pattern["description"].lower():
            conviction = min(conviction + 1, 10)
            signal_list.append("Volume spike")
    else:  # SHORT
        if technical.macd_crossover == "bearish" and "MACD" not in best_pattern["description"]:
            conviction = min(conviction + 1, 10)
            signal_list.append("MACD bearish crossover")
        if technical.rsi_divergence == "bearish" and "divergence" not in best_pattern["description"]:
            conviction = min(conviction + 1, 10)
            signal_list.append("Bearish RSI divergence")

    # Penalize low liquidity
    if not fundamental.volume_adequate:
        conviction = max(conviction - 2, 1)
        signal_list.append("LOW LIQUIDITY WARNING")

    # Minimum conviction threshold
    if conviction < 4:
        return None

    entry, target, stop = _compute_entry_target_stop(
        coin, direction, technical, ohlcv
    )
    risk_level = _assess_risk(coin, technical, ohlcv)
    time_horizon = _determine_time_horizon(patterns)

    # Build notes
    notes_parts = []
    if fundamental.dev_activity_score > 0:
        notes_parts.append(f"Dev score: {fundamental.dev_activity_score}/10")
    if fundamental.is_dev_dead:
        notes_parts.append(
            f"No dev activity for {fundamental.days_since_last_commit}d"
        )
    if technical.adx is not None:
        trend_str = f"ADX={technical.adx:.0f}"
        if technical.trend_direction:
            trend_str += f" ({technical.trend_direction})"
        notes_parts.append(trend_str)

    return Opportunity(
        coin_id=coin.id,
        symbol=coin.symbol,
        name=coin.name,
        direction=direction,
        conviction_score=conviction,
        risk_level=risk_level,
        time_horizon=time_horizon,
        entry_price=entry,
        target_price=target,
        stop_loss=stop,
        signals=signal_list,
        daily_volume_usd=coin.total_volume,
        notes="; ".join(notes_parts),
    )


def identify_watchlist_item(
    coin: CoinMarketData,
    technical: TechnicalSignals,
    fundamental: FundamentalSignals,
) -> Optional[WatchlistItem]:
    """
    Identify coins showing early signals that aren't strong enough
    for a full opportunity yet.
    """
    reasons = []
    signals = []

    # RSI approaching extremes
    if technical.rsi_14 is not None:
        if 30 <= technical.rsi_14 <= 35:
            reasons.append(f"RSI approaching oversold ({technical.rsi_14:.0f})")
            signals.append("near_oversold")
        elif 65 <= technical.rsi_14 <= 70:
            reasons.append(f"RSI approaching overbought ({technical.rsi_14:.0f})")
            signals.append("near_overbought")

    # Volume picking up but not yet a spike
    if technical.volume_ratio and 1.3 <= technical.volume_ratio < config.VOLUME_SPIKE_MULTIPLIER:
        reasons.append(f"Volume rising ({technical.volume_ratio:.1f}x avg)")
        signals.append("volume_rising")

    # MACD approaching crossover (histogram shrinking)
    if technical.macd_histogram is not None:
        if 0 < technical.macd_histogram < abs(technical.macd_signal or 1) * 0.2:
            reasons.append("MACD histogram narrowing (potential bearish cross)")
            signals.append("macd_narrowing_bear")
        elif -abs(technical.macd_signal or 1) * 0.2 < technical.macd_histogram < 0:
            reasons.append("MACD histogram narrowing (potential bullish cross)")
            signals.append("macd_narrowing_bull")

    # Dev activity declining (was active, now slowing)
    if fundamental.days_since_last_commit and 90 <= fundamental.days_since_last_commit < 180:
        reasons.append(
            f"Dev activity slowing ({fundamental.days_since_last_commit}d since last commit)"
        )
        signals.append("dev_slowing")

    if not reasons:
        return None

    return WatchlistItem(
        coin_id=coin.id,
        symbol=coin.symbol,
        name=coin.name,
        reason="; ".join(reasons),
        signals=signals,
    )


def rank_opportunities(
    opportunities: list[Opportunity],
) -> list[Opportunity]:
    """
    Rank opportunities by conviction score (descending),
    with ties broken by volume (higher volume preferred).
    """
    return sorted(
        opportunities,
        key=lambda o: (o.conviction_score, o.daily_volume_usd),
        reverse=True,
    )
