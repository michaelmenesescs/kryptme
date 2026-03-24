"""
Options flow analysis module.

Processes Unusual Whales data to extract actionable signals:
  - Unusual options activity (big premium, volume spikes)
  - Bullish/bearish flow sentiment
  - Dark pool large block trades
  - Congress and insider smart money moves
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from scanner import config

logger = logging.getLogger(__name__)


@dataclass
class FlowAlert:
    """A single notable options flow alert."""

    ticker: str
    strike: Optional[float] = None
    expiry: Optional[str] = None
    call_put: Optional[str] = None  # "call" or "put"
    sentiment: Optional[str] = None  # "bullish", "bearish", "neutral"
    premium: float = 0.0
    volume: int = 0
    open_interest: int = 0
    description: str = ""


@dataclass
class DarkPoolTrade:
    """A notable dark pool transaction."""

    ticker: str
    price: float = 0.0
    size: int = 0
    notional: float = 0.0  # price * size
    description: str = ""


@dataclass
class CongressTrade:
    """A congressional stock trade."""

    politician: str
    ticker: str
    transaction_type: str = ""  # "purchase", "sale"
    amount: str = ""
    date: str = ""
    description: str = ""


@dataclass
class InsiderTrade:
    """An insider trade (Form 4)."""

    insider_name: str
    ticker: str
    transaction_type: str = ""
    shares: int = 0
    price: float = 0.0
    description: str = ""


@dataclass
class MarketTide:
    """Market-wide options sentiment."""

    call_premium: float = 0.0
    put_premium: float = 0.0
    call_volume: int = 0
    put_volume: int = 0
    sentiment: str = "neutral"  # "bullish", "bearish", "neutral"
    put_call_ratio: float = 0.0
    description: str = ""


@dataclass
class OptionsSnapshot:
    """Complete options/flow snapshot for the daily report."""

    flow_alerts: list[FlowAlert] = field(default_factory=list)
    darkpool_trades: list[DarkPoolTrade] = field(default_factory=list)
    congress_trades: list[CongressTrade] = field(default_factory=list)
    insider_trades: list[InsiderTrade] = field(default_factory=list)
    market_tide: Optional[MarketTide] = None
    earnings_premarket: list[dict] = field(default_factory=list)
    earnings_afterhours: list[dict] = field(default_factory=list)
    news: list[dict] = field(default_factory=list)


def _parse_float(val, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def _parse_int(val, default: int = 0) -> int:
    try:
        return int(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def analyze_flow_alerts(raw_alerts: list[dict]) -> list[FlowAlert]:
    """
    Process raw flow alert data from UW API into structured FlowAlerts.
    Filters to notable alerts (high premium, unusual volume).
    """
    alerts = []
    for item in raw_alerts:
        premium = _parse_float(item.get("premium") or item.get("ask_price"))
        volume = _parse_int(item.get("volume"))
        oi = _parse_int(item.get("open_interest"))

        ticker = item.get("ticker") or item.get("symbol") or "?"
        call_put = (item.get("call_put") or item.get("option_type") or "").lower()
        sentiment = (item.get("sentiment") or "").lower()
        strike = _parse_float(item.get("strike") or item.get("strike_price"))
        expiry = item.get("expiry") or item.get("expiration_date") or ""

        # Build description
        cp_label = "Call" if "call" in call_put else "Put" if "put" in call_put else "?"
        sent_label = sentiment.title() if sentiment else "Unknown"
        desc = (
            f"{ticker} ${strike:.0f} {cp_label} exp {expiry} — "
            f"{sent_label} — ${premium:,.0f} premium, {volume:,} vol"
        )

        alerts.append(
            FlowAlert(
                ticker=ticker,
                strike=strike,
                expiry=expiry,
                call_put=call_put,
                sentiment=sentiment,
                premium=premium,
                volume=volume,
                open_interest=oi,
                description=desc,
            )
        )

    # Sort by premium descending, take top N
    alerts.sort(key=lambda a: a.premium, reverse=True)
    return alerts[: config.MAX_OPTIONS_FLOW_ITEMS]


def analyze_darkpool(raw_trades: list[dict]) -> list[DarkPoolTrade]:
    """Process raw dark pool data into structured trades."""
    trades = []
    for item in raw_trades:
        ticker = item.get("ticker") or item.get("symbol") or "?"
        price = _parse_float(item.get("price"))
        size = _parse_int(item.get("size") or item.get("volume"))
        notional = price * size

        desc = f"{ticker} — {size:,} shares @ ${price:.2f} (${notional:,.0f} notional)"
        trades.append(
            DarkPoolTrade(
                ticker=ticker,
                price=price,
                size=size,
                notional=notional,
                description=desc,
            )
        )

    trades.sort(key=lambda t: t.notional, reverse=True)
    return trades[: config.MAX_DARKPOOL_ITEMS]


def analyze_congress_trades(raw_trades: list[dict]) -> list[CongressTrade]:
    """Process raw congress trade data."""
    trades = []
    for item in raw_trades:
        politician = item.get("politician") or item.get("representative") or "Unknown"
        ticker = item.get("ticker") or item.get("symbol") or "?"
        tx_type = (
            item.get("transaction_type") or item.get("type") or ""
        ).lower()
        amount = item.get("amount") or item.get("range") or ""
        date = item.get("date") or item.get("transaction_date") or ""

        action = "bought" if "purchase" in tx_type or "buy" in tx_type else "sold"
        desc = f"{politician} {action} {ticker} — {amount} on {date}"

        trades.append(
            CongressTrade(
                politician=politician,
                ticker=ticker,
                transaction_type=tx_type,
                amount=str(amount),
                date=str(date),
                description=desc,
            )
        )

    return trades[: config.MAX_CONGRESS_ITEMS]


def analyze_insider_trades(raw_trades: list[dict]) -> list[InsiderTrade]:
    """Process raw insider trade data."""
    trades = []
    for item in raw_trades:
        name = item.get("insider_name") or item.get("name") or "Unknown"
        ticker = item.get("ticker") or item.get("symbol") or "?"
        tx_type = (item.get("transaction_type") or item.get("type") or "").lower()
        shares = _parse_int(item.get("shares") or item.get("quantity"))
        price = _parse_float(item.get("price"))

        action = "bought" if "purchase" in tx_type or "buy" in tx_type or "acquisition" in tx_type else "sold"
        value = shares * price if price > 0 else 0
        desc = f"{name} {action} {shares:,} shares of {ticker}"
        if value > 0:
            desc += f" (${value:,.0f})"

        trades.append(
            InsiderTrade(
                insider_name=name,
                ticker=ticker,
                transaction_type=tx_type,
                shares=shares,
                price=price,
                description=desc,
            )
        )

    # Sort by value (shares * price)
    trades.sort(key=lambda t: t.shares * t.price, reverse=True)
    return trades[: config.MAX_CONGRESS_ITEMS]  # reuse same limit


def analyze_market_tide(raw_tide: dict) -> Optional[MarketTide]:
    """Process market tide data into structured summary."""
    if not raw_tide:
        return None

    call_premium = _parse_float(raw_tide.get("call_premium"))
    put_premium = _parse_float(raw_tide.get("put_premium"))
    call_volume = _parse_int(raw_tide.get("call_volume"))
    put_volume = _parse_int(raw_tide.get("put_volume"))

    total_premium = call_premium + put_premium
    pc_ratio = put_volume / call_volume if call_volume > 0 else 0.0

    if total_premium > 0:
        call_pct = call_premium / total_premium * 100
        if call_pct > 60:
            sentiment = "bullish"
        elif call_pct < 40:
            sentiment = "bearish"
        else:
            sentiment = "neutral"
    else:
        sentiment = "neutral"

    desc = (
        f"Market Tide: {sentiment.title()} — "
        f"Call premium ${call_premium:,.0f} vs Put premium ${put_premium:,.0f} — "
        f"P/C ratio {pc_ratio:.2f}"
    )

    return MarketTide(
        call_premium=call_premium,
        put_premium=put_premium,
        call_volume=call_volume,
        put_volume=put_volume,
        sentiment=sentiment,
        put_call_ratio=round(pc_ratio, 3),
        description=desc,
    )


def build_options_snapshot(uw_data: dict) -> OptionsSnapshot:
    """
    Build a complete OptionsSnapshot from raw Unusual Whales data.

    Args:
        uw_data: Dict from UnusualWhalesFetcher.fetch_market_snapshot()

    Returns:
        OptionsSnapshot with all parsed and analyzed data.
    """
    if not uw_data:
        return OptionsSnapshot()

    snapshot = OptionsSnapshot(
        flow_alerts=analyze_flow_alerts(uw_data.get("flow_alerts", [])),
        market_tide=analyze_market_tide(uw_data.get("market_tide", {})),
        earnings_premarket=uw_data.get("earnings_premarket", []),
        earnings_afterhours=uw_data.get("earnings_afterhours", []),
        news=uw_data.get("news", []),
    )

    if config.UW_INCLUDE_DARKPOOL:
        snapshot.darkpool_trades = analyze_darkpool(
            uw_data.get("darkpool", [])
        )

    if config.UW_INCLUDE_CONGRESS:
        snapshot.congress_trades = analyze_congress_trades(
            uw_data.get("congress", [])
        )

    if config.UW_INCLUDE_INSIDER:
        snapshot.insider_trades = analyze_insider_trades(
            uw_data.get("insider", [])
        )

    logger.info(
        "Options snapshot: %d flow alerts, %d darkpool, %d congress, %d insider",
        len(snapshot.flow_alerts),
        len(snapshot.darkpool_trades),
        len(snapshot.congress_trades),
        len(snapshot.insider_trades),
    )

    return snapshot
