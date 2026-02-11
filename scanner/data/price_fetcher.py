"""
Fetches price, volume, and market data from CoinGecko API.
"""

import logging
import time
from typing import Optional

import pandas as pd
import requests

from scanner import config
from scanner.data.models import CoinMarketData

logger = logging.getLogger(__name__)

# CoinGecko free tier: 10-30 calls/min depending on endpoint
_RATE_LIMIT_DELAY = 2.5  # seconds between requests


class PriceFetcher:
    """Fetches cryptocurrency market data from CoinGecko."""

    def __init__(self):
        self.base_url = config.COINGECKO_API_URL
        self.session = requests.Session()
        if config.COINGECKO_API_KEY:
            self.session.headers["x-cg-demo-key"] = config.COINGECKO_API_KEY

    def _get(self, endpoint: str, params: Optional[dict] = None) -> dict | list:
        url = f"{self.base_url}{endpoint}"
        try:
            resp = self.session.get(url, params=params, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.HTTPError as e:
            if resp.status_code == 429:
                logger.warning("Rate limited by CoinGecko, waiting 60s...")
                time.sleep(60)
                return self._get(endpoint, params)
            logger.error("HTTP error fetching %s: %s", endpoint, e)
            raise
        except requests.exceptions.RequestException as e:
            logger.error("Request error fetching %s: %s", endpoint, e)
            raise

    def fetch_top_coins(self, n: int = config.TOP_N_COINS) -> list[CoinMarketData]:
        """Fetch top N coins by market cap with current market data."""
        coins = []
        per_page = 250
        pages = (n + per_page - 1) // per_page

        for page in range(1, pages + 1):
            logger.info("Fetching market data page %d/%d...", page, pages)
            data = self._get(
                "/coins/markets",
                params={
                    "vs_currency": "usd",
                    "order": "market_cap_desc",
                    "per_page": min(per_page, n - len(coins)),
                    "page": page,
                    "sparkline": "false",
                },
            )

            for item in data:
                coins.append(
                    CoinMarketData(
                        id=item["id"],
                        symbol=item.get("symbol", "").upper(),
                        name=item.get("name", ""),
                        current_price=item.get("current_price") or 0.0,
                        market_cap=item.get("market_cap") or 0.0,
                        total_volume=item.get("total_volume") or 0.0,
                        price_change_24h=item.get("price_change_24h") or 0.0,
                        price_change_percentage_24h=item.get(
                            "price_change_percentage_24h"
                        )
                        or 0.0,
                        market_cap_rank=item.get("market_cap_rank"),
                    )
                )

            if page < pages:
                time.sleep(_RATE_LIMIT_DELAY)

        logger.info("Fetched market data for %d coins.", len(coins))
        return coins[:n]

    def fetch_ohlcv(self, coin_id: str, days: int = 90) -> pd.DataFrame:
        """
        Fetch daily OHLCV data for a single coin.

        Returns a DataFrame with columns:
            timestamp, open, high, low, close, volume
        """
        logger.debug("Fetching OHLCV for %s (%d days)...", coin_id, days)
        time.sleep(_RATE_LIMIT_DELAY)

        # CoinGecko /ohlc endpoint gives OHLC (no volume)
        ohlc_data = self._get(
            f"/coins/{coin_id}/ohlc",
            params={"vs_currency": "usd", "days": str(days)},
        )

        # Volume comes from market_chart
        chart_data = self._get(
            f"/coins/{coin_id}/market_chart",
            params={"vs_currency": "usd", "days": str(days)},
        )

        if not ohlc_data:
            return pd.DataFrame(
                columns=["timestamp", "open", "high", "low", "close", "volume"]
            )

        df_ohlc = pd.DataFrame(
            ohlc_data, columns=["timestamp", "open", "high", "low", "close"]
        )
        df_ohlc["timestamp"] = pd.to_datetime(df_ohlc["timestamp"], unit="ms")
        df_ohlc["date"] = df_ohlc["timestamp"].dt.date

        # Aggregate to daily OHLCV
        daily = (
            df_ohlc.groupby("date")
            .agg(
                timestamp=("timestamp", "first"),
                open=("open", "first"),
                high=("high", "max"),
                low=("low", "min"),
                close=("close", "last"),
            )
            .reset_index(drop=True)
        )

        # Add volume data
        if chart_data.get("total_volumes"):
            df_vol = pd.DataFrame(
                chart_data["total_volumes"], columns=["timestamp", "volume"]
            )
            df_vol["timestamp"] = pd.to_datetime(df_vol["timestamp"], unit="ms")
            df_vol["date"] = df_vol["timestamp"].dt.date
            daily_vol = (
                df_vol.groupby("date")
                .agg(volume=("volume", "sum"))
                .reset_index()
            )
            daily["date"] = daily["timestamp"].dt.date
            daily = daily.merge(daily_vol, on="date", how="left")
            daily.drop(columns=["date"], inplace=True)
        else:
            daily["volume"] = 0.0

        daily["volume"] = daily["volume"].fillna(0.0)
        daily = daily.sort_values("timestamp").reset_index(drop=True)

        return daily

    def fetch_ohlcv_batch(
        self, coin_ids: list[str], days: int = 90
    ) -> dict[str, pd.DataFrame]:
        """Fetch OHLCV data for multiple coins."""
        results = {}
        for i, coin_id in enumerate(coin_ids):
            logger.info(
                "Fetching OHLCV %d/%d: %s", i + 1, len(coin_ids), coin_id
            )
            try:
                results[coin_id] = self.fetch_ohlcv(coin_id, days)
            except Exception as e:
                logger.warning("Failed to fetch OHLCV for %s: %s", coin_id, e)
                results[coin_id] = pd.DataFrame(
                    columns=["timestamp", "open", "high", "low", "close", "volume"]
                )
        return results
