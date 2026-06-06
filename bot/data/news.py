import logging
import requests
from bot import config
from bot.data.models import NewsSignal

logger = logging.getLogger(__name__)

_session = requests.Session()

BULLISH_KEYWORDS = frozenset([
    "surge", "rally", "all-time high", "ath", "bullish", "breakout",
    "adoption", "etf", "approval", "buy", "gain", "rise", "inflow",
    "accumulation", "upgrade", "institutional", "halving",
])
BEARISH_KEYWORDS = frozenset([
    "crash", "dump", "bearish", "sell", "ban", "hack", "exploit",
    "regulation", "lawsuit", "fine", "sanctions", "war", "attack",
    "fraud", "scam", "arrest", "tension", "conflict", "shutdown",
    "loss", "fall", "plunge", "liquidation",
])


class NewsFetcher:
    def fetch(self) -> NewsSignal:
        if not config.CRYPTOPANIC_API_KEY:
            return NewsSignal(bullish_count=0, bearish_count=0, neutral_count=0, raw_value=0.0)

        try:
            resp = _session.get(
                f"{config.CRYPTOPANIC_BASE_URL}/posts/",
                params={
                    "auth_token": config.CRYPTOPANIC_API_KEY,
                    "currencies": "BTC",
                    "public": "true",
                    "kind": "news",
                    "filter": "hot",
                },
                timeout=10,
            )
            resp.raise_for_status()
            posts = resp.json().get("results", [])[:20]

            bullish = bearish = neutral = 0
            scores = []
            for post in posts:
                title = post.get("title", "").lower()
                votes = post.get("votes", {})
                s = self._score_post(title, votes)
                scores.append(s)
                if s > 0.1:
                    bullish += 1
                elif s < -0.1:
                    bearish += 1
                else:
                    neutral += 1

            total = bullish + bearish + neutral
            raw = (bullish - bearish) / total if total > 0 else 0.0
            raw = max(-1.0, min(1.0, raw))

            return NewsSignal(
                bullish_count=bullish,
                bearish_count=bearish,
                neutral_count=neutral,
                raw_value=raw,
            )
        except Exception as e:
            logger.error("News fetch failed: %s", e)
            return NewsSignal(bullish_count=0, bearish_count=0, neutral_count=0, raw_value=0.0)

    def _score_post(self, title: str, votes: dict) -> float:
        title = title.lower()
        keyword_score = 0.0
        for kw in BULLISH_KEYWORDS:
            if kw in title:
                keyword_score += 1.0
        for kw in BEARISH_KEYWORDS:
            if kw in title:
                keyword_score -= 1.0

        liked    = votes.get("liked", 0) or 0
        disliked = votes.get("disliked", 0) or 0
        vote_denom = liked + disliked
        vote_score = (liked - disliked) / vote_denom * 0.5 if vote_denom > 0 else 0.0

        return max(-1.0, min(1.0, keyword_score + vote_score))
