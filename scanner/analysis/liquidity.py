"""
Liquidity filtering module.

Filters out coins with insufficient liquidity to avoid
getting trapped in positions that can't be exited.
"""

import logging
from typing import Optional

import pandas as pd

from scanner import config
from scanner.data.models import CoinMarketData

logger = logging.getLogger(__name__)


def passes_volume_filter(coin: CoinMarketData) -> bool:
    """Check if a coin meets the minimum daily volume requirement."""
    return coin.total_volume >= config.MIN_DAILY_VOLUME_USD


def estimate_slippage(
    coin: CoinMarketData, position_size_usd: float = 10000
) -> float:
    """
    Estimate rough slippage for a given position size.

    Uses a simple heuristic: slippage increases as position size
    becomes a larger fraction of daily volume.

    Returns estimated slippage as a percentage (e.g., 0.5 = 0.5%).
    """
    if coin.total_volume <= 0:
        return 100.0  # effectively untradeable

    volume_fraction = position_size_usd / coin.total_volume

    # Simple model: slippage grows quadratically with volume fraction
    # At 0.1% of daily volume, ~0.1% slippage
    # At 1% of daily volume, ~1% slippage
    # At 10% of daily volume, ~10% slippage (danger zone)
    slippage = volume_fraction * 100

    return round(slippage, 3)


def compute_volume_consistency(volumes: pd.Series, window: int = 30) -> float:
    """
    Check how consistent daily volume has been over a window.

    Returns a ratio of min/mean volume. Higher = more consistent.
    Low values suggest the volume might be unreliable or wash-traded.
    """
    if len(volumes) < window:
        return 0.0

    recent = volumes.iloc[-window:]
    mean_vol = recent.mean()
    if mean_vol <= 0:
        return 0.0

    min_vol = recent.min()
    return round(float(min_vol / mean_vol), 3)


def assess_liquidity(
    coin: CoinMarketData, ohlcv: Optional[pd.DataFrame] = None
) -> dict:
    """
    Full liquidity assessment for a coin.

    Returns dict with:
      - passes_filter: bool
      - daily_volume_usd: float
      - slippage_10k: estimated slippage for $10k position
      - slippage_50k: estimated slippage for $50k position
      - volume_consistency: ratio (0-1)
      - warnings: list of warning strings
    """
    result = {
        "passes_filter": passes_volume_filter(coin),
        "daily_volume_usd": coin.total_volume,
        "slippage_10k": estimate_slippage(coin, 10000),
        "slippage_50k": estimate_slippage(coin, 50000),
        "volume_consistency": 0.0,
        "warnings": [],
    }

    if not result["passes_filter"]:
        result["warnings"].append(
            f"Low liquidity: ${coin.total_volume:,.0f} daily volume "
            f"(min ${config.MIN_DAILY_VOLUME_USD:,.0f})"
        )

    if result["slippage_10k"] > 1.0:
        result["warnings"].append(
            f"High slippage risk: ~{result['slippage_10k']:.1f}% on $10k position"
        )

    if ohlcv is not None and "volume" in ohlcv.columns and len(ohlcv) >= 30:
        result["volume_consistency"] = compute_volume_consistency(ohlcv["volume"])
        if result["volume_consistency"] < 0.1:
            result["warnings"].append(
                "Inconsistent volume: possible wash trading or thin market"
            )

    return result
