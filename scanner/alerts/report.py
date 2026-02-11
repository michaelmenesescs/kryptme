"""
Report generation module.

Produces formatted daily reports as plain text and saves them to disk.
"""

import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from scanner import config
from scanner.data.models import Opportunity, WatchlistItem

logger = logging.getLogger(__name__)


def _format_price(price: float) -> str:
    """Format price with appropriate decimal places."""
    if price >= 1000:
        return f"${price:,.2f}"
    elif price >= 1:
        return f"${price:.4f}"
    elif price >= 0.01:
        return f"${price:.6f}"
    else:
        return f"${price:.8f}"


def _format_volume(volume: float) -> str:
    """Format volume in human-readable form."""
    if volume >= 1_000_000_000:
        return f"${volume / 1_000_000_000:.1f}B"
    elif volume >= 1_000_000:
        return f"${volume / 1_000_000:.1f}M"
    elif volume >= 1_000:
        return f"${volume / 1_000:.0f}K"
    return f"${volume:.0f}"


def _format_opportunity(idx: int, opp: Opportunity) -> str:
    """Format a single opportunity for the report."""
    lines = [
        f"{idx}. {opp.name} ({opp.symbol}) - Score: {opp.conviction_score}/10 - "
        f"Risk: {opp.risk_level.value}",
        f"   Entry: {_format_price(opp.entry_price)} | "
        f"Target: {_format_price(opp.target_price)} | "
        f"Stop: {_format_price(opp.stop_loss)}",
        f"   R:R Ratio: {opp.reward_risk_ratio}:1 | "
        f"Horizon: {opp.time_horizon.value}",
        f"   Signals: {', '.join(opp.signals)}",
        f"   Liquidity: {_format_volume(opp.daily_volume_usd)} daily volume",
    ]
    if opp.notes:
        lines.append(f"   Notes: {opp.notes}")
    return "\n".join(lines)


def generate_report(
    long_opportunities: list[Opportunity],
    short_opportunities: list[Opportunity],
    watchlist: list[WatchlistItem],
    coins_scanned: int = 0,
    scan_duration_seconds: float = 0,
) -> str:
    """
    Generate the full daily report as a formatted text string.
    """
    now = datetime.now(timezone.utc)
    separator = "=" * 60

    sections = [
        separator,
        "CRYPTO OPPORTUNITY SCANNER - DAILY REPORT",
        separator,
        f"Date: {now.strftime('%Y-%m-%d %H:%M UTC')}",
        f"Coins scanned: {coins_scanned}",
        f"Scan duration: {scan_duration_seconds:.0f}s",
        "",
    ]

    # Long setups
    sections.append(f"{'-' * 40}")
    sections.append(f"LONG SETUPS ({len(long_opportunities)}):")
    sections.append(f"{'-' * 40}")
    if long_opportunities:
        for i, opp in enumerate(long_opportunities, 1):
            sections.append(_format_opportunity(i, opp))
            sections.append("")
    else:
        sections.append("  No high-conviction long setups found today.")
        sections.append("")

    # Short setups
    sections.append(f"{'-' * 40}")
    sections.append(f"SHORT SETUPS ({len(short_opportunities)}):")
    sections.append(f"{'-' * 40}")
    if short_opportunities:
        for i, opp in enumerate(short_opportunities, 1):
            sections.append(_format_opportunity(i, opp))
            sections.append("")
    else:
        sections.append("  No high-conviction short setups found today.")
        sections.append("")

    # Watchlist
    sections.append(f"{'-' * 40}")
    sections.append(f"WATCH LIST ({len(watchlist)}):")
    sections.append(f"{'-' * 40}")
    if watchlist:
        for item in watchlist:
            sections.append(f"  - {item.name} ({item.symbol}): {item.reason}")
    else:
        sections.append("  No coins on watchlist today.")

    sections.append("")
    sections.append(separator)
    sections.append("END OF REPORT")
    sections.append(separator)

    return "\n".join(sections)


def generate_telegram_summary(
    long_opportunities: list[Opportunity],
    short_opportunities: list[Opportunity],
) -> str:
    """
    Generate a shorter summary suitable for Telegram messages.
    Telegram has a 4096 character limit per message.
    """
    now = datetime.now(timezone.utc)
    lines = [
        f"📊 *Crypto Scanner* — {now.strftime('%Y-%m-%d')}",
        "",
    ]

    if long_opportunities:
        lines.append("*LONG SETUPS:*")
        for opp in long_opportunities[:config.MAX_LONG_OPPORTUNITIES]:
            lines.append(
                f"🟢 *{opp.symbol}* ({opp.conviction_score}/10) "
                f"{opp.risk_level.value} risk"
            )
            lines.append(
                f"  Entry: {_format_price(opp.entry_price)} → "
                f"Target: {_format_price(opp.target_price)}"
            )
            lines.append(f"  _{', '.join(opp.signals[:3])}_")
            lines.append("")

    if short_opportunities:
        lines.append("*SHORT SETUPS:*")
        for opp in short_opportunities[:config.MAX_SHORT_OPPORTUNITIES]:
            lines.append(
                f"🔴 *{opp.symbol}* ({opp.conviction_score}/10) "
                f"{opp.risk_level.value} risk"
            )
            lines.append(
                f"  Entry: {_format_price(opp.entry_price)} → "
                f"Target: {_format_price(opp.target_price)}"
            )
            lines.append(f"  _{', '.join(opp.signals[:3])}_")
            lines.append("")

    if not long_opportunities and not short_opportunities:
        lines.append("No high-conviction setups found today.")

    return "\n".join(lines)


def save_report(report_text: str) -> str:
    """Save report to disk. Returns the file path."""
    output_dir = Path(config.REPORT_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    filename = f"scan_report_{now.strftime('%Y%m%d_%H%M%S')}.txt"
    filepath = output_dir / filename

    filepath.write_text(report_text, encoding="utf-8")
    logger.info("Report saved to %s", filepath)
    return str(filepath)
