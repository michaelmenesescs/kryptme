"""
Unusual Whales API data fetcher.

Pulls options flow, dark pool transactions, congress trades,
and market overview data from the Unusual Whales REST API.

Requires a UW_API_KEY set in scanner/.env.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Optional

import requests

from scanner import config

logger = logging.getLogger(__name__)

UW_BASE_URL = "https://api.unusualwhales.com/api"
_RATE_LIMIT_DELAY = 0.6  # ~100 requests/min to stay under 120/min limit


class UnusualWhalesFetcher:
    """Fetches options and market data from Unusual Whales API."""

    def __init__(self):
        self.api_key = config.UW_API_KEY
        self.session = requests.Session()
        if self.api_key:
            self.session.headers["Authorization"] = f"Bearer {self.api_key}"
        self.session.headers["Accept"] = "application/json"

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get(self, endpoint: str, params: Optional[dict] = None) -> dict:
        if not self.is_configured():
            logger.debug("UW API not configured, skipping %s", endpoint)
            return {}

        url = f"{UW_BASE_URL}{endpoint}"
        time.sleep(_RATE_LIMIT_DELAY)

        try:
            resp = self.session.get(url, params=params, timeout=30)
            if resp.status_code == 401:
                logger.error("UW API auth failed — check UW_API_KEY")
                return {}
            if resp.status_code == 429:
                logger.warning("UW rate limited, waiting 30s...")
                time.sleep(30)
                return self._get(endpoint, params)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            logger.warning("UW API error for %s: %s", endpoint, e)
            return {}

    # ── Options Flow ─────────────────────────────────────────────

    def fetch_flow_alerts(self, limit: int = 50) -> list[dict]:
        """
        Fetch recent unusual options flow alerts.

        Returns list of flow alert dicts with keys like:
          ticker, strike, expiry, call_put, sentiment, premium, volume, etc.
        """
        data = self._get("/option-trades/flow-alerts", params={"limit": limit})
        return data.get("data", [])

    def fetch_stock_flow(self, ticker: str) -> list[dict]:
        """Fetch recent options flow alerts for a specific stock."""
        data = self._get(f"/stock/{ticker}/flow-alerts")
        return data.get("data", [])

    def fetch_option_chains(self, ticker: str, expiry: Optional[str] = None) -> list[dict]:
        """
        Fetch options chain for a ticker.

        Args:
            ticker: Stock symbol (e.g. "AAPL")
            expiry: Optional expiry date string (YYYY-MM-DD)
        """
        params = {}
        if expiry:
            params["expiry"] = expiry
        data = self._get(f"/stock/{ticker}/option-chains", params=params)
        return data.get("data", [])

    def fetch_stock_iv_rank(self, ticker: str) -> dict:
        """Fetch IV rank and IV percentile for a ticker."""
        data = self._get(f"/stock/{ticker}/iv-rank")
        return data.get("data", {}) if isinstance(data.get("data"), dict) else {}

    def fetch_max_pain(self, ticker: str) -> dict:
        """Fetch max pain data for a ticker."""
        data = self._get(f"/stock/{ticker}/max-pain")
        return data.get("data", {}) if isinstance(data.get("data"), dict) else {}

    def fetch_greek_exposure(self, ticker: str) -> dict:
        """Fetch options greek exposure (GEX, DEX, etc.) for a ticker."""
        data = self._get(f"/stock/{ticker}/greek-exposure")
        return data.get("data", {}) if isinstance(data.get("data"), dict) else {}

    # ── Dark Pool ────────────────────────────────────────────────

    def fetch_darkpool_recent(self, limit: int = 50) -> list[dict]:
        """
        Fetch recent dark pool transactions.

        Returns list of dicts with keys like:
          ticker, price, size, volume, nbbo_ask, nbbo_bid, etc.
        """
        data = self._get("/darkpool/recent", params={"limit": limit})
        return data.get("data", [])

    def fetch_darkpool_ticker(self, ticker: str) -> list[dict]:
        """Fetch dark pool transactions for a specific ticker."""
        data = self._get(f"/darkpool/{ticker}")
        return data.get("data", [])

    # ── Congress Trades ──────────────────────────────────────────

    def fetch_congress_recent(self, limit: int = 50) -> list[dict]:
        """
        Fetch recent congressional stock trades.

        Returns list of dicts with keys like:
          politician, ticker, transaction_type, amount, date, etc.
        """
        data = self._get("/congress/recent-trades", params={"limit": limit})
        return data.get("data", [])

    def fetch_congress_late_reports(self, limit: int = 20) -> list[dict]:
        """Fetch congresspeople who filed trades late."""
        data = self._get("/congress/late-reports", params={"limit": limit})
        return data.get("data", [])

    # ── Insider Trades ───────────────────────────────────────────

    def fetch_insider_recent(self, limit: int = 50) -> list[dict]:
        """Fetch recent insider transactions (Form 4 filings)."""
        data = self._get("/insider/recent", params={"limit": limit})
        return data.get("data", [])

    # ── Market Overview ──────────────────────────────────────────

    def fetch_market_tide(self) -> dict:
        """
        Fetch market-wide options tide (call vs put volume/premium).

        Returns dict with call_premium, put_premium, call_volume, etc.
        """
        data = self._get("/market/market-tide")
        return data.get("data", {}) if isinstance(data.get("data"), dict) else {}

    def fetch_sector_etf_tide(self) -> list[dict]:
        """Fetch options flow by sector ETF."""
        data = self._get("/market/sector-tide")
        return data.get("data", [])

    # ── Earnings ─────────────────────────────────────────────────

    def fetch_earnings_premarket(self) -> list[dict]:
        """Fetch stocks reporting earnings in premarket today."""
        data = self._get("/earnings/premarket")
        return data.get("data", [])

    def fetch_earnings_afterhours(self) -> list[dict]:
        """Fetch stocks reporting earnings after hours today."""
        data = self._get("/earnings/afterhours")
        return data.get("data", [])

    # ── Screener ─────────────────────────────────────────────────

    def fetch_option_screener(self, params: Optional[dict] = None) -> list[dict]:
        """
        Fetch options screener results.

        Params can include filters like min_premium, min_volume,
        call_put, sentiment, etc.
        """
        data = self._get("/screener/option-contracts", params=params)
        return data.get("data", [])

    # ── News ─────────────────────────────────────────────────────

    def fetch_news(self, limit: int = 20) -> list[dict]:
        """Fetch recent market news headlines."""
        data = self._get("/news/headlines", params={"limit": limit})
        return data.get("data", [])

    # ── Batch fetch for scanner integration ──────────────────────

    def fetch_market_snapshot(self) -> dict:
        """
        Fetch a broad market snapshot for the daily report.

        Returns a dict with keys:
          flow_alerts, darkpool, congress, market_tide,
          earnings_premarket, earnings_afterhours, news
        """
        if not self.is_configured():
            return {}

        logger.info("Fetching Unusual Whales market snapshot...")

        snapshot = {
            "flow_alerts": self.fetch_flow_alerts(limit=30),
            "darkpool": self.fetch_darkpool_recent(limit=30),
            "congress": self.fetch_congress_recent(limit=20),
            "insider": self.fetch_insider_recent(limit=20),
            "market_tide": self.fetch_market_tide(),
            "earnings_premarket": self.fetch_earnings_premarket(),
            "earnings_afterhours": self.fetch_earnings_afterhours(),
            "news": self.fetch_news(limit=15),
        }

        counts = {k: len(v) if isinstance(v, list) else 1 for k, v in snapshot.items() if v}
        logger.info("UW snapshot: %s", counts)

        return snapshot

    def fetch_ticker_options_summary(self, ticker: str) -> dict:
        """
        Fetch a complete options summary for a single ticker.

        Returns dict with iv_rank, max_pain, greek_exposure, flow_alerts.
        """
        if not self.is_configured():
            return {}

        return {
            "iv_rank": self.fetch_stock_iv_rank(ticker),
            "max_pain": self.fetch_max_pain(ticker),
            "greek_exposure": self.fetch_greek_exposure(ticker),
            "flow_alerts": self.fetch_stock_flow(ticker),
        }
