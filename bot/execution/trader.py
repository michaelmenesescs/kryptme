import json
import logging
import time
import requests
from bot import config
from bot.data.models import Side, TradeDecision

logger = logging.getLogger(__name__)

_session = requests.Session()


class Trader:
    def execute(self, decision: TradeDecision) -> TradeDecision:
        if decision.side is None or decision.stake_usd == 0:
            return decision
        if config.DRY_RUN:
            return self._simulate(decision)
        return self._place_order(decision)

    # ------------------------------------------------------------------ #

    def _simulate(self, decision: TradeDecision) -> TradeDecision:
        logger.info(
            "[DRY RUN] BUY %s | market=%s | price=%.4f | stake=$%.2f | edge=%.1f%%",
            decision.side.value,
            decision.market.condition_id[:8],
            decision.market.yes_price if decision.side == Side.YES else decision.market.no_price,
            decision.stake_usd,
            decision.edge * 100,
        )
        decision.executed = True
        return decision

    def _place_order(self, decision: TradeDecision) -> TradeDecision:
        try:
            from eth_account import Account
            from eth_account.messages import encode_typed_data
        except ImportError:
            raise ImportError(
                "Live trading requires eth_account. "
                "Install it with: pip install eth-account\n"
                "Or set DRY_RUN=true for paper trading."
            )

        token_id = (
            decision.market.yes_token_id
            if decision.side == Side.YES
            else decision.market.no_token_id
        )
        price = (
            decision.market.yes_price
            if decision.side == Side.YES
            else decision.market.no_price
        )
        size = round(decision.stake_usd / price, 2)

        order = {
            "orderType":  "FOK",
            "side":       "BUY",
            "tokenID":    token_id,
            "price":      str(round(price, 4)),
            "size":       str(size),
            "funder":     config.POLY_WALLET_ADDRESS,
            "nonce":      str(int(time.time() * 1000)),
            "expiration": str(int(time.time()) + 120),
        }

        body = json.dumps(order)
        headers = self._clob_headers("POST", "/order", body)

        try:
            resp = _session.post(
                f"{config.POLY_CLOB_BASE_URL}/order",
                data=body,
                headers=headers,
                timeout=15,
            )
            resp.raise_for_status()
            logger.info("Order placed: %s", resp.json())
            decision.executed = True
        except Exception as e:
            logger.error("Order placement failed: %s", e)

        return decision

    @staticmethod
    def _clob_headers(method: str, path: str, body: str = "") -> dict:
        import hashlib
        import hmac as _hmac
        ts  = str(int(time.time()))
        msg = ts + method.upper() + path + body
        sig = _hmac.new(
            config.POLY_API_SECRET.encode(),
            msg.encode(),
            hashlib.sha256,
        ).hexdigest()
        return {
            "POLY-API-KEY":    config.POLY_API_KEY,
            "POLY-SIGNATURE":  sig,
            "POLY-TIMESTAMP":  ts,
            "POLY-PASSPHRASE": config.POLY_API_PASSPHRASE,
            "Content-Type":    "application/json",
        }
