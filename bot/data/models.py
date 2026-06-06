from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Side(Enum):
    YES = "YES"   # BTC price higher in the 15-min window
    NO  = "NO"    # BTC price lower in the 15-min window


@dataclass
class Market:
    condition_id:  str
    question:      str
    yes_token_id:  str
    no_token_id:   str
    end_date_iso:  str
    yes_price:     float   # implied probability of YES (0–1)
    no_price:      float   # implied probability of NO  (0–1)
    active:        bool = True


@dataclass
class OrderBookSignal:
    """
    Bid/ask wall imbalance near BTC spot on Binance.
    raw_value in [-1, +1]: positive = more bid depth (bullish).
    """
    raw_value:      float
    bid_depth_usd:  float
    ask_depth_usd:  float
    timestamp:      datetime = field(default_factory=datetime.utcnow)


@dataclass
class FundingSignal:
    """
    Binance perpetual funding rate + open-interest direction.
    raw_value in [-1, +1]: negative funding → shorts pay longs → bullish squeeze (+1).
    """
    funding_rate:      float   # raw 8-h rate (e.g. 0.0001 = 0.01%)
    open_interest_usd: float
    oi_change_pct:     float   # % change vs previous poll
    raw_value:         float
    timestamp:         datetime = field(default_factory=datetime.utcnow)


@dataclass
class LiquidationSignal:
    """
    Net liquidation direction from Binance allForceOrders (last N hours).
    raw_value in [-1, +1]: +1 = dominated by short liquidations (forced buys → bullish).
    """
    long_liq_usd:   float
    short_liq_usd:  float
    raw_value:      float
    timestamp:      datetime = field(default_factory=datetime.utcnow)


@dataclass
class NewsSignal:
    """
    CryptoPanic BTC sentiment.
    raw_value in [-1, +1]: +1 = net bullish.
    """
    bullish_count:  int
    bearish_count:  int
    neutral_count:  int
    raw_value:      float
    timestamp:      datetime = field(default_factory=datetime.utcnow)


@dataclass
class CompositeSignal:
    """Weighted aggregate of all four microstructure signals."""
    score:       float           # final [-1, +1]
    orderbook:   OrderBookSignal
    funding:     FundingSignal
    liquidation: LiquidationSignal
    news:        NewsSignal
    timestamp:   datetime = field(default_factory=datetime.utcnow)


@dataclass
class TradeDecision:
    market:         Market
    composite_score: float
    estimated_prob:  float   # our p(YES) estimate [0, 1]
    implied_prob:    float   # market's implied p(YES)
    edge:            float   # estimated_prob − implied_prob (for the chosen side)
    side:            Optional[Side]
    stake_usd:       float
    executed:        bool = False
    dry_run:         bool = True
    timestamp:       datetime = field(default_factory=datetime.utcnow)
