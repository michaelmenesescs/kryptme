"""
Data models used across the scanner.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Direction(Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class RiskLevel(Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class TimeHorizon(Enum):
    SCALP = "Scalp (hours)"
    SWING = "Swing (days)"
    POSITION = "Position (weeks)"


@dataclass
class CoinMarketData:
    """Raw market data for a single coin."""

    id: str
    symbol: str
    name: str
    current_price: float
    market_cap: float
    total_volume: float  # 24h volume in USD
    price_change_24h: float
    price_change_percentage_24h: float
    market_cap_rank: Optional[int] = None
    # Historical OHLCV stored as list of [timestamp, open, high, low, close]
    ohlcv_daily: list = field(default_factory=list)
    volumes_daily: list = field(default_factory=list)  # [timestamp, volume]


@dataclass
class GitHubActivity:
    """Development activity metrics from GitHub."""

    repo_url: str
    total_commits_90d: int = 0
    total_commits_30d: int = 0
    contributors_active_30d: int = 0
    contributors_active_90d: int = 0
    last_commit_date: Optional[datetime] = None
    days_since_last_commit: Optional[int] = None
    open_issues: int = 0
    open_prs: int = 0
    stars: int = 0
    forks: int = 0


@dataclass
class TechnicalSignals:
    """Technical indicator values for a coin."""

    coin_id: str
    rsi_14: Optional[float] = None
    macd_line: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    macd_crossover: Optional[str] = None  # "bullish", "bearish", None
    adx: Optional[float] = None
    volume_ratio: Optional[float] = None  # current vol / 30d avg
    volume_spike: bool = False
    trend_direction: Optional[str] = None  # "up", "down", "sideways"
    rsi_divergence: Optional[str] = None  # "bullish", "bearish", None
    support_level: Optional[float] = None
    resistance_level: Optional[float] = None


@dataclass
class FundamentalSignals:
    """Fundamental analysis signals for a coin."""

    coin_id: str
    dev_activity_score: float = 0.0  # 0-10
    is_dev_dead: bool = False  # no commits > threshold
    days_since_last_commit: Optional[int] = None
    liquidity_ratio: Optional[float] = None  # market_cap / daily_volume
    volume_adequate: bool = True


@dataclass
class Opportunity:
    """A scored trading opportunity."""

    coin_id: str
    symbol: str
    name: str
    direction: Direction
    conviction_score: int  # 1-10
    risk_level: RiskLevel
    time_horizon: TimeHorizon
    entry_price: float
    target_price: float
    stop_loss: float
    signals: list = field(default_factory=list)
    daily_volume_usd: float = 0.0
    notes: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def reward_risk_ratio(self) -> float:
        if self.direction == Direction.LONG:
            reward = self.target_price - self.entry_price
            risk = self.entry_price - self.stop_loss
        else:
            reward = self.entry_price - self.target_price
            risk = self.stop_loss - self.entry_price
        return round(reward / risk, 2) if risk > 0 else 0.0


@dataclass
class WatchlistItem:
    """A coin showing early signals, not yet a full opportunity."""

    coin_id: str
    symbol: str
    name: str
    reason: str
    signals: list = field(default_factory=list)
