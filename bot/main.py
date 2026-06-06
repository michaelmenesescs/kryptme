import argparse
import logging
import time

from bot import config
from bot.data.funding import FundingFetcher
from bot.data.news import NewsFetcher
from bot.data.orderbook import OrderBookFetcher
from bot.data.polymarket import PolymarketFetcher
from bot.signals.aggregator import aggregate
from bot.strategy.edge import evaluate_market
from bot.execution.trader import Trader
from bot.alerts.telegram import send_trade_alert


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else getattr(logging, config.LOG_LEVEL, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run_cycle(
    poly:     PolymarketFetcher,
    ob:       OrderBookFetcher,
    funding:  FundingFetcher,
    news:     NewsFetcher,
    trader:   Trader,
    bankroll: float,
) -> list:
    markets = poly.fetch_btc_15min_markets()
    if not markets:
        logging.getLogger(__name__).warning("No active BTC 15-min markets found — skipping cycle.")
        return []

    ob_signal  = ob.fetch()
    fund_sig   = funding.fetch_funding()
    liq_sig    = funding.fetch_liquidations()
    news_sig   = news.fetch()

    composite = aggregate(ob_signal, fund_sig, liq_sig, news_sig)

    decisions = []
    for market in markets:
        decision = evaluate_market(market, composite, bankroll)
        if decision.side is not None:
            decision = trader.execute(decision)
            send_trade_alert(decision)
        decisions.append(decision)

    return decisions


def main() -> None:
    parser = argparse.ArgumentParser(description="Kryptme — Polymarket BTC 15-min trading bot")
    parser.add_argument("--dry-run",  action="store_true", help="Force paper trading mode")
    parser.add_argument("--once",     action="store_true", help="Run one cycle then exit")
    parser.add_argument("--bankroll", type=float, default=1000.0, help="Capital in USD for Kelly sizing")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    _setup_logging(args.verbose)
    logger = logging.getLogger(__name__)

    if args.dry_run:
        config.DRY_RUN = True

    logger.info(
        "Kryptme Polymarket bot starting | DRY_RUN=%s | bankroll=$%.2f | poll=%ds",
        config.DRY_RUN,
        args.bankroll,
        config.POLL_INTERVAL_SECONDS,
    )

    poly    = PolymarketFetcher()
    ob      = OrderBookFetcher()
    funding = FundingFetcher()
    news    = NewsFetcher()
    trader  = Trader()

    if args.once:
        run_cycle(poly, ob, funding, news, trader, args.bankroll)
        return

    while True:
        try:
            run_cycle(poly, ob, funding, news, trader, args.bankroll)
        except Exception:
            logger.exception("Cycle error — sleeping before retry")
        logger.debug("Sleeping %ds...", config.POLL_INTERVAL_SECONDS)
        time.sleep(config.POLL_INTERVAL_SECONDS)
