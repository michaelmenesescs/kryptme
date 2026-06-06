import logging
import requests
from bot import config
from bot.data.models import OrderBookSignal

logger = logging.getLogger(__name__)

_session = requests.Session()


class OrderBookFetcher:
    def fetch(self) -> OrderBookSignal:
        try:
            resp = _session.get(
                f"{config.BINANCE_BASE_URL}/api/v3/depth",
                params={"symbol": "BTCUSDT", "limit": config.ORDERBOOK_LIMIT},
                timeout=5,
            )
            resp.raise_for_status()
            book = resp.json()
            return self._compute_signal(book["bids"], book["asks"])
        except Exception as e:
            logger.error("Order book fetch failed: %s", e)
            return OrderBookSignal(raw_value=0.0, bid_depth_usd=0.0, ask_depth_usd=0.0)

    def _compute_signal(self, bids: list, asks: list) -> OrderBookSignal:
        if not bids or not asks:
            return OrderBookSignal(raw_value=0.0, bid_depth_usd=0.0, ask_depth_usd=0.0)

        best_bid = float(bids[0][0])
        best_ask = float(asks[0][0])
        mid = (best_bid + best_ask) / 2.0
        window = mid * config.ORDERBOOK_DEPTH_WINDOW_PCT

        bid_depth = sum(
            float(p) * float(q)
            for p, q in bids
            if abs(mid - float(p)) <= window
        )
        ask_depth = sum(
            float(p) * float(q)
            for p, q in asks
            if abs(float(p) - mid) <= window
        )

        total = bid_depth + ask_depth
        raw = (bid_depth - ask_depth) / total if total > 0 else 0.0
        raw = max(-1.0, min(1.0, raw))

        return OrderBookSignal(
            raw_value=raw,
            bid_depth_usd=bid_depth,
            ask_depth_usd=ask_depth,
        )
