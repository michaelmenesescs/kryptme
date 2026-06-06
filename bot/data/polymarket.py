import hashlib
import hmac
import logging
import time
from typing import Optional
import requests
from bot import config
from bot.data.models import Market

logger = logging.getLogger(__name__)

_session = requests.Session()

_BTC_TERMS       = ("bitcoin", "btc")
_TIME_TERMS      = ("15 min", "15-min", "15min", "fifteen")
_DIRECTION_TERMS = ("higher", "lower", "above", "below")


class PolymarketFetcher:
    def fetch_btc_15min_markets(self) -> list[Market]:
        """Return active BTC 15-minute Up/Down markets from Polymarket Gamma API."""
        try:
            resp = _session.get(
                f"{config.POLY_GAMMA_BASE_URL}/markets",
                params={"active": "true", "closed": "false", "limit": 200, "tag_slug": "bitcoin"},
                timeout=10,
            )
            resp.raise_for_status()
            raw_markets = resp.json() if isinstance(resp.json(), list) else resp.json().get("data", [])
        except Exception as e:
            logger.error("Polymarket market fetch failed: %s", e)
            return []

        markets = []
        for raw in raw_markets:
            m = self._parse_market(raw)
            if m:
                markets.append(m)

        logger.info("Found %d active BTC 15-min markets", len(markets))
        return markets

    def _parse_market(self, raw: dict) -> Optional[Market]:
        question = raw.get("question", "")
        slug     = raw.get("slug", "")
        combined = (question + " " + slug).lower()

        if not any(t in combined for t in _BTC_TERMS):
            return None
        if not any(t in combined for t in _TIME_TERMS):
            return None
        if not any(t in combined for t in _DIRECTION_TERMS):
            return None

        if raw.get("closed") or not raw.get("active", True):
            return None

        tokens = raw.get("tokens", [])
        yes_tok = next((t for t in tokens if t.get("outcome", "").lower() == "yes"), None)
        no_tok  = next((t for t in tokens if t.get("outcome", "").lower() == "no"),  None)

        if not yes_tok or not no_tok:
            return None

        return Market(
            condition_id  = raw.get("conditionId", raw.get("condition_id", "")),
            question      = question,
            yes_token_id  = yes_tok.get("token_id", ""),
            no_token_id   = no_tok.get("token_id", ""),
            end_date_iso  = raw.get("endDateIso", raw.get("end_date_iso", "")),
            yes_price     = float(yes_tok.get("price", 0.5)),
            no_price      = float(no_tok.get("price", 0.5)),
            active        = True,
        )

    # ------------------------------------------------------------------ #
    # CLOB auth helpers (HMAC-SHA256 on timestamp+method+path+body)
    # ------------------------------------------------------------------ #
    def _clob_headers(self, method: str, path: str, body: str = "") -> dict:
        ts = str(int(time.time()))
        message = ts + method.upper() + path + body
        sig = hmac.new(
            config.POLY_API_SECRET.encode(),
            message.encode(),
            hashlib.sha256,
        ).hexdigest()
        return {
            "POLY-API-KEY":     config.POLY_API_KEY,
            "POLY-SIGNATURE":   sig,
            "POLY-TIMESTAMP":   ts,
            "POLY-PASSPHRASE":  config.POLY_API_PASSPHRASE,
            "Content-Type":     "application/json",
        }
