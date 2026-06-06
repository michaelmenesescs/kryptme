import logging
import requests
from bot import config
from bot.data.models import Side, TradeDecision

logger = logging.getLogger(__name__)

_API_BASE   = "https://api.telegram.org"
_MAX_LENGTH = 4000


def is_configured() -> bool:
    return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)


def send_trade_alert(decision: TradeDecision) -> bool:
    """Send a formatted trade decision alert. Returns True on success."""
    if not is_configured():
        logger.debug("Telegram not configured, skipping alert.")
        return True

    if decision.side is None:
        direction = "NO TRADE"
        header    = "⏸"
    elif decision.side == Side.YES:
        direction = "YES (BTC UP ↑)"
        header    = "🟢"
    else:
        direction = "NO (BTC DOWN ↓)"
        header    = "🔴"

    mode = "[DRY RUN]" if decision.dry_run else "[LIVE]"

    lines = [
        f"{header} *Kryptme Polymarket Bot* {mode}",
        "",
        f"*Market:* {decision.market.question[:100]}",
        f"*Side:* {direction}",
        f"*Our p(YES):* {decision.estimated_prob:.1%}",
        f"*Market price:* {decision.implied_prob:.1%}",
        f"*Edge:* {decision.edge:+.1%}",
        f"*Composite score:* {decision.composite_score:+.3f}",
        f"*Stake:* ${decision.stake_usd:.2f} USDC",
        f"*Executed:* {'Yes' if decision.executed else 'No'}",
    ]
    text = "\n".join(lines)
    return send_message(text)


def send_message(text: str, parse_mode: str = "Markdown") -> bool:
    """Send a raw message, chunking if necessary."""
    if not is_configured():
        return True

    url = f"{_API_BASE}/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    chunks = _split_message(text)
    success = True
    for chunk in chunks:
        try:
            resp = requests.post(
                url,
                json={
                    "chat_id":    config.TELEGRAM_CHAT_ID,
                    "text":       chunk,
                    "parse_mode": parse_mode,
                },
                timeout=10,
            )
            resp.raise_for_status()
        except Exception as e:
            logger.error("Telegram send failed: %s", e)
            success = False
    return success


def _split_message(text: str) -> list[str]:
    if len(text) <= _MAX_LENGTH:
        return [text]
    chunks = []
    while text:
        chunks.append(text[:_MAX_LENGTH])
        text = text[_MAX_LENGTH:]
    return chunks
