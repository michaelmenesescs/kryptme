"""
Crypto Opportunity Scanner - Main orchestrator.

Coordinates the full scanning pipeline:
  1. Data collection (prices, volumes, GitHub activity)
  2. Technical analysis
  3. Fundamental analysis
  4. Pattern recognition
  5. Scoring & filtering
  6. Report generation
  7. Alert delivery

Usage:
  python -m scanner.main              # Run a single scan
  python -m scanner.main --schedule   # Run on a schedule
  python -m scanner.main --dry-run    # Scan without sending alerts
"""

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from typing import Optional

from scanner import config
from scanner.alerts import email_alert
from scanner.alerts import report as report_module
from scanner.alerts import telegram
from scanner.analysis import fundamental as fundamental_module
from scanner.analysis import liquidity as liquidity_module
from scanner.analysis import patterns as patterns_module
from scanner.analysis import technical as technical_module
from scanner.analysis import options_flow as options_flow_module
from scanner.data.models import Direction, Opportunity, WatchlistItem
from scanner.data.price_fetcher import PriceFetcher
from scanner.data.github_fetcher import GitHubFetcher
from scanner.data.unusual_whales import UnusualWhalesFetcher
from scanner.scoring import scorer

logger = logging.getLogger("scanner")


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def run_scan(
    top_n: int = config.TOP_N_COINS,
    skip_github: bool = False,
    dry_run: bool = False,
) -> dict:
    """
    Execute a full scan cycle.

    Args:
        top_n: Number of top coins to scan.
        skip_github: Skip GitHub fetching (faster, for testing).
        dry_run: Generate report but don't send alerts (Telegram/email).

    Returns:
        dict with keys: long_opportunities, short_opportunities,
                        watchlist, report_text, report_path
    """
    start_time = time.time()
    logger.info("Starting scan of top %d coins...", top_n)

    # ── Step 1: Data Collection ──────────────────────────────────
    logger.info("Step 1/6: Fetching market data...")
    price_fetcher = PriceFetcher()
    coins = price_fetcher.fetch_top_coins(top_n)
    logger.info("Got market data for %d coins.", len(coins))

    # Filter by minimum volume before expensive OHLCV fetches
    liquid_coins = [
        c for c in coins if liquidity_module.passes_volume_filter(c)
    ]
    logger.info(
        "%d coins pass volume filter ($%s+ daily volume).",
        len(liquid_coins),
        f"{config.MIN_DAILY_VOLUME_USD:,.0f}",
    )

    # Fetch OHLCV for liquid coins only
    logger.info("Fetching OHLCV data for %d coins...", len(liquid_coins))
    coin_ids = [c.id for c in liquid_coins]
    ohlcv_data = price_fetcher.fetch_ohlcv_batch(coin_ids, days=90)

    # GitHub activity (optional, slow)
    github_data: dict = {}
    if not skip_github:
        logger.info("Step 2/6: Fetching GitHub activity...")
        github_fetcher = GitHubFetcher()
        github_data = github_fetcher.fetch_activity_batch(coin_ids)
    else:
        logger.info("Step 2/6: Skipping GitHub activity (--skip-github).")

    # ── Step 2-4: Analysis ───────────────────────────────────────
    logger.info("Step 3/6: Running technical analysis...")
    all_opportunities: list[Opportunity] = []
    all_watchlist: list[WatchlistItem] = []

    for coin in liquid_coins:
        ohlcv = ohlcv_data.get(coin.id)
        if ohlcv is None or ohlcv.empty:
            continue

        # Technical analysis
        tech_signals = technical_module.analyze(coin.id, ohlcv)

        # Fundamental analysis
        github_activity = github_data.get(coin.id)
        fund_signals = fundamental_module.analyze(
            coin.id, coin, github_activity
        )

        # Pattern recognition
        detected_patterns = patterns_module.scan_all_patterns(
            coin, tech_signals, fund_signals, ohlcv
        )

        # Scoring
        opportunity = scorer.score_opportunity(
            coin, tech_signals, fund_signals, detected_patterns, ohlcv
        )
        if opportunity:
            all_opportunities.append(opportunity)
        else:
            # Check for watchlist
            watch_item = scorer.identify_watchlist_item(
                coin, tech_signals, fund_signals
            )
            if watch_item:
                all_watchlist.append(watch_item)

    # ── Step 4b: Options Flow (Unusual Whales) ────────────────────
    options_snapshot = None
    uw_fetcher = UnusualWhalesFetcher()
    if uw_fetcher.is_configured():
        logger.info("Fetching Unusual Whales options data...")
        uw_raw = uw_fetcher.fetch_market_snapshot()
        options_snapshot = options_flow_module.build_options_snapshot(uw_raw)
    else:
        logger.info("Unusual Whales not configured (no UW_API_KEY) — skipping options data.")

    # ── Step 5: Ranking & Filtering ──────────────────────────────
    logger.info("Step 4/6: Ranking opportunities...")

    # Split into longs and shorts
    longs = scorer.rank_opportunities(
        [o for o in all_opportunities if o.direction == Direction.LONG]
    )
    shorts = scorer.rank_opportunities(
        [o for o in all_opportunities if o.direction == Direction.SHORT]
    )

    # Cap to configured max
    top_longs = longs[: config.MAX_LONG_OPPORTUNITIES]
    top_shorts = shorts[: config.MAX_SHORT_OPPORTUNITIES]
    top_watchlist = all_watchlist[: config.MAX_WATCHLIST]

    logger.info(
        "Found %d long, %d short opportunities, %d watchlist items.",
        len(top_longs),
        len(top_shorts),
        len(top_watchlist),
    )

    # ── Step 6: Report Generation ────────────────────────────────
    logger.info("Step 5/6: Generating report...")
    elapsed = time.time() - start_time

    report_text = report_module.generate_report(
        top_longs,
        top_shorts,
        top_watchlist,
        coins_scanned=len(liquid_coins),
        scan_duration_seconds=elapsed,
        options_snapshot=options_snapshot,
    )

    # Save to disk
    report_path = report_module.save_report(report_text)
    logger.info("Report saved: %s", report_path)

    # Print to console
    print("\n" + report_text + "\n")

    # ── Step 7: Alert Delivery ───────────────────────────────────
    logger.info("Step 6/6: Sending alerts...")

    if not dry_run:
        # -- Telegram --
        if telegram.is_configured():
            telegram_summary = report_module.generate_telegram_summary(
                top_longs, top_shorts
            )
            if telegram.send_message(telegram_summary):
                logger.info("Telegram daily digest sent.")
            else:
                logger.error("Failed to send Telegram digest.")

            # High-conviction real-time alerts
            high_conviction = [
                o
                for o in top_longs + top_shorts
                if o.conviction_score >= config.HIGH_CONVICTION_THRESHOLD
            ]
            for opp in high_conviction:
                alert_text = (
                    f"🚨 *HIGH CONVICTION ALERT*\n\n"
                    f"{'🟢 LONG' if opp.direction == Direction.LONG else '🔴 SHORT'} "
                    f"*{opp.symbol}* — Score: {opp.conviction_score}/10\n"
                    f"Entry: {opp.entry_price} | Target: {opp.target_price} | "
                    f"Stop: {opp.stop_loss}\n"
                    f"Signals: {', '.join(opp.signals)}"
                )
                telegram.send_message(alert_text)
        else:
            logger.info("Telegram not configured — skipping.")

        # -- Email --
        if email_alert.is_configured():
            html_report = report_module.generate_html_report(
                top_longs,
                top_shorts,
                top_watchlist,
                coins_scanned=len(liquid_coins),
                scan_duration_seconds=elapsed,
                options_snapshot=options_snapshot,
            )
            now = datetime.now(timezone.utc)
            subject = (
                f"Daily Report — {now.strftime('%b %d, %Y')} — "
                f"{len(top_longs)} long, {len(top_shorts)} short"
            )
            if email_alert.send_report(
                subject=subject,
                html_body=html_report,
                plain_body=report_text,
            ):
                logger.info("Email report sent.")
            else:
                logger.error("Failed to send email report.")
        else:
            logger.info("Email not configured — skipping.")
    else:
        logger.info("Dry run — skipping alerts.")

    total_elapsed = time.time() - start_time
    logger.info("Scan complete in %.0fs.", total_elapsed)

    return {
        "long_opportunities": top_longs,
        "short_opportunities": top_shorts,
        "watchlist": top_watchlist,
        "options_snapshot": options_snapshot,
        "report_text": report_text,
        "report_path": report_path,
    }


def run_scheduled(top_n: int, skip_github: bool, dry_run: bool) -> None:
    """Run the scanner on a schedule using the schedule library."""
    import schedule

    def job():
        try:
            run_scan(top_n=top_n, skip_github=skip_github, dry_run=dry_run)
        except Exception:
            logger.exception("Scan failed")

    interval = config.SCAN_INTERVAL_HOURS
    schedule.every(interval).hours.do(job)
    logger.info("Scheduler started. Running every %d hours.", interval)

    # Run immediately on startup
    job()

    while True:
        schedule.run_pending()
        time.sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crypto Opportunity Scanner Agent"
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="Run on a recurring schedule instead of a single scan.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate report but don't send alerts (Telegram/email).",
    )
    parser.add_argument(
        "--skip-github",
        action="store_true",
        help="Skip GitHub activity fetching (faster scans).",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=config.TOP_N_COINS,
        help=f"Number of top coins to scan (default: {config.TOP_N_COINS}).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )

    args = parser.parse_args()
    setup_logging(verbose=args.verbose)

    if args.schedule:
        run_scheduled(
            top_n=args.top_n,
            skip_github=args.skip_github,
            dry_run=args.dry_run,
        )
    else:
        run_scan(
            top_n=args.top_n,
            skip_github=args.skip_github,
            dry_run=args.dry_run,
        )


if __name__ == "__main__":
    main()
