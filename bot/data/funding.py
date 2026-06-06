import logging
import time
import requests
from bot import config
from bot.data.models import FundingSignal, LiquidationSignal

logger = logging.getLogger(__name__)

_session = requests.Session()


class FundingFetcher:
    def __init__(self):
        self._prev_oi: float = 0.0

    def fetch_funding(self) -> FundingSignal:
        try:
            # Funding rate
            fr_resp = _session.get(
                f"{config.BINANCE_FUTURES_URL}/fapi/v1/premiumIndex",
                params={"symbol": "BTCUSDT"},
                timeout=5,
            )
            fr_resp.raise_for_status()
            funding_rate = float(fr_resp.json()["lastFundingRate"])

            # Open interest
            oi_resp = _session.get(
                f"{config.BINANCE_FUTURES_URL}/fapi/v1/openInterest",
                params={"symbol": "BTCUSDT"},
                timeout=5,
            )
            oi_resp.raise_for_status()

            # Get BTC price for OI in USD
            price_resp = _session.get(
                f"{config.BINANCE_FUTURES_URL}/fapi/v1/ticker/price",
                params={"symbol": "BTCUSDT"},
                timeout=5,
            )
            price_resp.raise_for_status()
            btc_price = float(price_resp.json()["price"])
            oi_btc = float(oi_resp.json()["openInterest"])
            oi_usd = oi_btc * btc_price

            oi_change_pct = (
                (oi_usd - self._prev_oi) / self._prev_oi * 100
                if self._prev_oi > 0 else 0.0
            )
            self._prev_oi = oi_usd

            raw = self._funding_to_raw(funding_rate, oi_change_pct)

            return FundingSignal(
                funding_rate=funding_rate,
                open_interest_usd=oi_usd,
                oi_change_pct=oi_change_pct,
                raw_value=raw,
            )
        except Exception as e:
            logger.error("Funding fetch failed: %s", e)
            return FundingSignal(
                funding_rate=0.0,
                open_interest_usd=0.0,
                oi_change_pct=0.0,
                raw_value=0.0,
            )

    def fetch_liquidations(self) -> LiquidationSignal:
        try:
            start_ms = int((time.time() - config.LIQUIDATION_LOOKBACK_HOURS * 3600) * 1000)
            resp = _session.get(
                f"{config.BINANCE_FUTURES_URL}/fapi/v1/allForceOrders",
                params={"symbol": "BTCUSDT", "startTime": start_ms, "limit": 1000},
                timeout=10,
            )
            resp.raise_for_status()
            orders = resp.json()

            long_liq = sum(
                float(o["origQty"]) * float(o["price"])
                for o in orders
                if o.get("side") == "SELL"  # long positions get sold when liquidated
            )
            short_liq = sum(
                float(o["origQty"]) * float(o["price"])
                for o in orders
                if o.get("side") == "BUY"   # short positions get bought when liquidated
            )

            total = long_liq + short_liq
            # More short liqs (forced buys) = upward pressure = bullish (+1)
            # More long liqs (forced sells) = downward pressure = bearish (-1)
            raw = (short_liq - long_liq) / total if total > 0 else 0.0
            raw = max(-1.0, min(1.0, raw))

            return LiquidationSignal(
                long_liq_usd=long_liq,
                short_liq_usd=short_liq,
                raw_value=raw,
            )
        except Exception as e:
            logger.error("Liquidation fetch failed: %s", e)
            return LiquidationSignal(long_liq_usd=0.0, short_liq_usd=0.0, raw_value=0.0)

    @staticmethod
    def _funding_to_raw(rate: float, oi_change_pct: float) -> float:
        """
        Negative funding (shorts paying longs) → bullish squeeze signal (+1).
        Positive funding (longs paying shorts) → crowded longs → bearish (-1).
        Typical 8-h rates range -0.003 to +0.003 (−0.3% to +0.3%).
        Rising OI amplifies whichever direction the funding rate already implies.
        """
        rate_raw = -max(-1.0, min(1.0, rate / 0.003))

        # Rising OI amplifies the existing funding bias; falling OI dampens it.
        oi_magnitude = min(abs(oi_change_pct) / 5.0, 0.2)
        oi_factor = rate_raw * oi_magnitude if oi_change_pct >= 0 else -rate_raw * oi_magnitude

        return max(-1.0, min(1.0, rate_raw + oi_factor))
