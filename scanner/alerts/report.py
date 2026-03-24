"""
Report generation module.

Produces formatted daily reports as plain text and saves them to disk.
"""

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from scanner import config
from scanner.analysis.options_flow import OptionsSnapshot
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


def _format_options_section(options: Optional[OptionsSnapshot]) -> list[str]:
    """Format the options flow section for plain-text report."""
    if options is None:
        return []

    lines = []
    div = "-" * 40

    # Market Tide
    if options.market_tide:
        lines.extend([div, "OPTIONS MARKET TIDE:", div])
        lines.append(f"  {options.market_tide.description}")
        lines.append("")

    # Unusual Flow
    if options.flow_alerts:
        lines.extend([div, f"UNUSUAL OPTIONS FLOW ({len(options.flow_alerts)}):", div])
        for alert in options.flow_alerts:
            lines.append(f"  {alert.description}")
        lines.append("")

    # Dark Pool
    if options.darkpool_trades:
        lines.extend([div, f"DARK POOL ({len(options.darkpool_trades)}):", div])
        for trade in options.darkpool_trades:
            lines.append(f"  {trade.description}")
        lines.append("")

    # Congress Trades
    if options.congress_trades:
        lines.extend([div, f"CONGRESS TRADES ({len(options.congress_trades)}):", div])
        for trade in options.congress_trades:
            lines.append(f"  {trade.description}")
        lines.append("")

    # Insider Trades
    if options.insider_trades:
        lines.extend([div, f"INSIDER TRADES ({len(options.insider_trades)}):", div])
        for trade in options.insider_trades:
            lines.append(f"  {trade.description}")
        lines.append("")

    return lines


def generate_report(
    long_opportunities: list[Opportunity],
    short_opportunities: list[Opportunity],
    watchlist: list[WatchlistItem],
    coins_scanned: int = 0,
    scan_duration_seconds: float = 0,
    options_snapshot: Optional[OptionsSnapshot] = None,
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

    # Options flow section (Unusual Whales)
    options_lines = _format_options_section(options_snapshot)
    if options_lines:
        sections.append(separator)
        sections.append("OPTIONS & SMART MONEY INTEL (via Unusual Whales)")
        sections.append(separator)
        sections.extend(options_lines)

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


def _html_options_section(options: Optional[OptionsSnapshot]) -> str:
    """Generate HTML for the options/smart money section."""
    if options is None:
        return ""

    parts = []

    # Market Tide
    if options.market_tide:
        tide = options.market_tide
        sent_colors = {"bullish": "#22c55e", "bearish": "#ef4444", "neutral": "#eab308"}
        sent_c = sent_colors.get(tide.sentiment, "#888")
        parts.append(f"""
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#6366f1;font-size:18px;">Options Market Tide</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
<tr style="background:#f8f9fa;">
<td style="padding:12px;text-align:center;">
<span style="font-size:16px;font-weight:bold;color:{sent_c};">{tide.sentiment.upper()}</span><br>
<span style="color:#888;font-size:12px;">Sentiment</span>
</td>
<td style="padding:12px;text-align:center;">
<span style="font-size:16px;font-weight:bold;color:#22c55e;">${tide.call_premium:,.0f}</span><br>
<span style="color:#888;font-size:12px;">Call Premium</span>
</td>
<td style="padding:12px;text-align:center;">
<span style="font-size:16px;font-weight:bold;color:#ef4444;">${tide.put_premium:,.0f}</span><br>
<span style="color:#888;font-size:12px;">Put Premium</span>
</td>
<td style="padding:12px;text-align:center;">
<span style="font-size:16px;font-weight:bold;">{tide.put_call_ratio:.2f}</span><br>
<span style="color:#888;font-size:12px;">P/C Ratio</span>
</td>
</tr>
</table>
</td>
</tr>""")

    # Unusual Flow Alerts
    if options.flow_alerts:
        flow_rows = []
        for a in options.flow_alerts:
            sent_c = "#22c55e" if "bullish" in (a.sentiment or "") else "#ef4444" if "bearish" in (a.sentiment or "") else "#888"
            flow_rows.append(
                f'<tr><td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f'<strong>{a.ticker}</strong></td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f'${a.strike:.0f} {"Call" if "call" in (a.call_put or "") else "Put"}</td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">{a.expiry}</td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f'<span style="color:{sent_c};font-weight:bold;">{(a.sentiment or "?").title()}</span></td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f'${a.premium:,.0f}</td>'
                f'<td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f'{a.volume:,}</td></tr>'
            )
        parts.append(f"""
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#6366f1;font-size:18px;">Unusual Options Flow ({len(options.flow_alerts)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
<tr style="background:#f8f9fa;">
<th style="padding:6px 12px;text-align:left;font-size:12px;">Ticker</th>
<th style="padding:6px 12px;text-align:left;font-size:12px;">Strike</th>
<th style="padding:6px 12px;text-align:left;font-size:12px;">Expiry</th>
<th style="padding:6px 12px;text-align:left;font-size:12px;">Sentiment</th>
<th style="padding:6px 12px;text-align:left;font-size:12px;">Premium</th>
<th style="padding:6px 12px;text-align:left;font-size:12px;">Volume</th>
</tr>
{"".join(flow_rows)}
</table>
</td>
</tr>""")

    # Dark Pool
    if options.darkpool_trades:
        dp_rows = "\n".join(
            f'<tr><td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
            f'{t.description}</td></tr>'
            for t in options.darkpool_trades
        )
        parts.append(f"""
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#6366f1;font-size:18px;">Dark Pool Activity ({len(options.darkpool_trades)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
{dp_rows}
</table>
</td>
</tr>""")

    # Congress Trades
    if options.congress_trades:
        cong_rows = "\n".join(
            f'<tr><td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
            f'{t.description}</td></tr>'
            for t in options.congress_trades
        )
        parts.append(f"""
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#6366f1;font-size:18px;">Congress Trades ({len(options.congress_trades)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
{cong_rows}
</table>
</td>
</tr>""")

    # Insider Trades
    if options.insider_trades:
        ins_rows = "\n".join(
            f'<tr><td style="padding:6px 12px;border-bottom:1px solid #eee;font-size:13px;">'
            f'{t.description}</td></tr>'
            for t in options.insider_trades
        )
        parts.append(f"""
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#6366f1;font-size:18px;">Insider Trades ({len(options.insider_trades)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
{ins_rows}
</table>
</td>
</tr>""")

    return "\n".join(parts)


def generate_html_report(
    long_opportunities: list[Opportunity],
    short_opportunities: list[Opportunity],
    watchlist: list[WatchlistItem],
    coins_scanned: int = 0,
    scan_duration_seconds: float = 0,
    options_snapshot: Optional[OptionsSnapshot] = None,
) -> str:
    """
    Generate the daily report as an HTML email body.
    Designed to render well in Gmail, Outlook, and Apple Mail.
    """
    now = datetime.now(timezone.utc)

    def _opp_rows(opps: list[Opportunity], color: str, icon: str) -> str:
        if not opps:
            return (
                '<tr><td colspan="6" style="padding:12px;color:#888;">'
                "No setups found today.</td></tr>"
            )
        rows = []
        for opp in opps:
            risk_colors = {"Low": "#22c55e", "Medium": "#eab308", "High": "#ef4444"}
            risk_c = risk_colors.get(opp.risk_level.value, "#888")
            rows.append(
                f"<tr>"
                f'<td style="padding:8px 12px;border-bottom:1px solid #eee;">'
                f"<strong>{icon} {opp.symbol}</strong><br>"
                f'<span style="color:#888;font-size:13px;">{opp.name}</span></td>'
                f'<td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:center;">'
                f'<span style="font-size:20px;font-weight:bold;">{opp.conviction_score}</span>'
                f'<span style="color:#888;font-size:13px;">/10</span></td>'
                f'<td style="padding:8px 12px;border-bottom:1px solid #eee;">'
                f'<span style="background:{risk_c};color:#fff;padding:2px 8px;'
                f'border-radius:4px;font-size:12px;">{opp.risk_level.value}</span></td>'
                f'<td style="padding:8px 12px;border-bottom:1px solid #eee;">'
                f"Entry: {_format_price(opp.entry_price)}<br>"
                f'<span style="color:#22c55e;">Target: {_format_price(opp.target_price)}</span><br>'
                f'<span style="color:#ef4444;">Stop: {_format_price(opp.stop_loss)}</span><br>'
                f'<span style="color:#888;font-size:12px;">R:R {opp.reward_risk_ratio}:1</span></td>'
                f'<td style="padding:8px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f"{'<br>'.join(opp.signals)}</td>"
                f'<td style="padding:8px 12px;border-bottom:1px solid #eee;font-size:13px;">'
                f"{_format_volume(opp.daily_volume_usd)}<br>"
                f'<span style="color:#888;">{opp.time_horizon.value}</span>'
                f"{'<br><em>' + opp.notes + '</em>' if opp.notes else ''}</td>"
                f"</tr>"
            )
        return "\n".join(rows)

    def _watchlist_items(items: list[WatchlistItem]) -> str:
        if not items:
            return '<li style="color:#888;">No coins on watchlist today.</li>'
        return "\n".join(
            f'<li style="margin-bottom:6px;"><strong>{w.symbol}</strong> '
            f"({w.name}): {w.reason}</li>"
            for w in items
        )

    table_header = (
        '<tr style="background:#f8f9fa;">'
        '<th style="padding:8px 12px;text-align:left;">Coin</th>'
        '<th style="padding:8px 12px;text-align:center;">Score</th>'
        '<th style="padding:8px 12px;text-align:left;">Risk</th>'
        '<th style="padding:8px 12px;text-align:left;">Levels</th>'
        '<th style="padding:8px 12px;text-align:left;">Signals</th>'
        '<th style="padding:8px 12px;text-align:left;">Details</th>'
        "</tr>"
    )

    html = f"""\
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#f4f4f7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f7;padding:24px 0;">
<tr><td align="center">
<table width="640" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:8px;overflow:hidden;box-shadow:0 1px 4px rgba(0,0,0,0.1);">

<!-- Header -->
<tr>
<td style="background:linear-gradient(135deg,#1e293b,#334155);padding:24px 32px;color:#fff;">
<h1 style="margin:0;font-size:22px;">Crypto Opportunity Scanner</h1>
<p style="margin:6px 0 0;color:#94a3b8;font-size:14px;">
Daily Report &mdash; {now.strftime('%B %d, %Y %H:%M UTC')} &middot;
{coins_scanned} coins scanned in {scan_duration_seconds:.0f}s
</p>
</td>
</tr>

<!-- Long Setups -->
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#16a34a;font-size:18px;">Long Setups ({len(long_opportunities)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
{table_header}
{_opp_rows(long_opportunities, '#22c55e', '&#9650;')}
</table>
</td>
</tr>

<!-- Short Setups -->
<tr>
<td style="padding:24px 32px 8px;">
<h2 style="margin:0 0 12px;color:#dc2626;font-size:18px;">Short Setups ({len(short_opportunities)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e5e7eb;border-radius:6px;overflow:hidden;">
{table_header}
{_opp_rows(short_opportunities, '#ef4444', '&#9660;')}
</table>
</td>
</tr>

<!-- Watchlist -->
<tr>
<td style="padding:24px 32px;">
<h2 style="margin:0 0 12px;color:#ca8a04;font-size:18px;">Watch List ({len(watchlist)})</h2>
<ul style="padding-left:20px;margin:0;">
{_watchlist_items(watchlist)}
</ul>
</td>
</tr>

{_html_options_section(options_snapshot)}

<!-- Footer -->
<tr>
<td style="background:#f8f9fa;padding:16px 32px;border-top:1px solid #e5e7eb;">
<p style="margin:0;color:#94a3b8;font-size:12px;text-align:center;">
Generated by Crypto Opportunity Scanner &middot;
This is not financial advice &middot; Always DYOR
</p>
</td>
</tr>

</table>
</td></tr>
</table>
</body>
</html>"""

    return html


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
