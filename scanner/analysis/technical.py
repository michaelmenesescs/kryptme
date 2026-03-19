"""
Technical analysis module.

Computes RSI, MACD, ADX, volume analysis, support/resistance levels,
and RSI divergence detection from OHLCV data.
"""

import logging
from typing import Optional

import numpy as np
import pandas as pd

from scanner import config
from scanner.data.models import TechnicalSignals

logger = logging.getLogger(__name__)


def compute_rsi(closes: pd.Series, period: int = config.RSI_PERIOD) -> pd.Series:
    """Compute Relative Strength Index."""
    delta = closes.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1 / period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period).mean()

    # When avg_loss is 0 (pure uptrend), RSI = 100
    # When avg_gain is 0 (pure downtrend), RSI = 0
    rs = avg_gain / avg_loss
    rs = rs.replace([np.inf, -np.inf], np.nan)
    rsi = 100 - (100 / (1 + rs))
    # Where avg_loss was 0 (rs=inf), RSI should be 100
    rsi = rsi.where(avg_loss != 0, 100.0)
    # Where avg_gain was 0, RSI should be 0
    rsi = rsi.where(avg_gain != 0, 0.0)
    return rsi


def compute_macd(
    closes: pd.Series,
    fast: int = config.MACD_FAST,
    slow: int = config.MACD_SLOW,
    signal: int = config.MACD_SIGNAL,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Compute MACD line, signal line, and histogram."""
    ema_fast = closes.ewm(span=fast, adjust=False).mean()
    ema_slow = closes.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def compute_adx(
    highs: pd.Series,
    lows: pd.Series,
    closes: pd.Series,
    period: int = config.ADX_PERIOD,
) -> pd.Series:
    """Compute Average Directional Index (ADX) for trend strength."""
    high_diff = highs.diff()
    low_diff = -lows.diff()

    plus_dm = pd.Series(np.where((high_diff > low_diff) & (high_diff > 0), high_diff, 0.0), index=highs.index)
    minus_dm = pd.Series(np.where((low_diff > high_diff) & (low_diff > 0), low_diff, 0.0), index=highs.index)

    tr1 = highs - lows
    tr2 = (highs - closes.shift()).abs()
    tr3 = (lows - closes.shift()).abs()
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    atr = true_range.ewm(alpha=1 / period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / period, min_periods=period).mean()
    return adx


def detect_rsi_divergence(
    closes: pd.Series, rsi: pd.Series, lookback: int = 14
) -> Optional[str]:
    """
    Detect bullish or bearish RSI divergence.

    Bullish: price makes lower low but RSI makes higher low.
    Bearish: price makes higher high but RSI makes lower high.
    """
    if len(closes) < lookback * 2:
        return None

    recent_close = closes.iloc[-lookback:]
    prior_close = closes.iloc[-lookback * 2 : -lookback]
    recent_rsi = rsi.iloc[-lookback:]
    prior_rsi = rsi.iloc[-lookback * 2 : -lookback]

    recent_low = recent_close.min()
    prior_low = prior_close.min()
    recent_rsi_low = recent_rsi.min()
    prior_rsi_low = prior_rsi.min()

    # Bullish divergence: lower price low but higher RSI low
    if recent_low < prior_low and recent_rsi_low > prior_rsi_low:
        return "bullish"

    recent_high = recent_close.max()
    prior_high = prior_close.max()
    recent_rsi_high = recent_rsi.max()
    prior_rsi_high = prior_rsi.max()

    # Bearish divergence: higher price high but lower RSI high
    if recent_high > prior_high and recent_rsi_high < prior_rsi_high:
        return "bearish"

    return None


def find_support_resistance(
    closes: pd.Series, window: int = 20
) -> tuple[Optional[float], Optional[float]]:
    """
    Simple support/resistance detection using rolling min/max.
    """
    if len(closes) < window:
        return None, None

    recent = closes.iloc[-window:]
    support = recent.min()
    resistance = recent.max()
    return float(support), float(resistance)


def detect_macd_crossover(
    macd_line: pd.Series, signal_line: pd.Series
) -> Optional[str]:
    """Detect if MACD crossed signal line in the last 3 bars."""
    if len(macd_line) < 4:
        return None

    for i in range(-3, 0):
        prev_diff = macd_line.iloc[i - 1] - signal_line.iloc[i - 1]
        curr_diff = macd_line.iloc[i] - signal_line.iloc[i]

        if prev_diff <= 0 and curr_diff > 0:
            return "bullish"
        if prev_diff >= 0 and curr_diff < 0:
            return "bearish"

    return None


def analyze(coin_id: str, ohlcv: pd.DataFrame) -> TechnicalSignals:
    """
    Run full technical analysis on a coin's OHLCV data.
    Returns a TechnicalSignals object with all computed indicators.
    """
    signals = TechnicalSignals(coin_id=coin_id)

    if ohlcv.empty or len(ohlcv) < 30:
        logger.debug("Insufficient data for %s (%d rows)", coin_id, len(ohlcv))
        return signals

    closes = ohlcv["close"].astype(float)
    highs = ohlcv["high"].astype(float)
    lows = ohlcv["low"].astype(float)
    volumes = ohlcv["volume"].astype(float)

    # RSI
    rsi = compute_rsi(closes)
    signals.rsi_14 = round(float(rsi.iloc[-1]), 2) if not rsi.empty else None

    # MACD
    macd_line, signal_line, histogram = compute_macd(closes)
    if not macd_line.empty:
        signals.macd_line = round(float(macd_line.iloc[-1]), 6)
        signals.macd_signal = round(float(signal_line.iloc[-1]), 6)
        signals.macd_histogram = round(float(histogram.iloc[-1]), 6)
        signals.macd_crossover = detect_macd_crossover(macd_line, signal_line)

    # ADX
    adx = compute_adx(highs, lows, closes)
    if not adx.empty and not np.isnan(adx.iloc[-1]):
        signals.adx = round(float(adx.iloc[-1]), 2)

    # Volume analysis
    if len(volumes) >= 30:
        avg_vol_30d = volumes.iloc[-30:].mean()
        current_vol = volumes.iloc[-1]
        if avg_vol_30d > 0:
            signals.volume_ratio = round(float(current_vol / avg_vol_30d), 2)
            signals.volume_spike = (
                signals.volume_ratio >= config.VOLUME_SPIKE_MULTIPLIER
            )

    # RSI divergence
    if signals.rsi_14 is not None:
        signals.rsi_divergence = detect_rsi_divergence(closes, rsi)

    # Trend direction from ADX and price action
    if signals.adx is not None and signals.adx >= config.ADX_TREND_THRESHOLD:
        if closes.iloc[-1] > closes.iloc[-5]:
            signals.trend_direction = "up"
        else:
            signals.trend_direction = "down"
    else:
        signals.trend_direction = "sideways"

    # Support / Resistance
    support, resistance = find_support_resistance(closes)
    signals.support_level = support
    signals.resistance_level = resistance

    return signals
