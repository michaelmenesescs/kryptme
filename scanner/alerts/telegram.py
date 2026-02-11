"""
Telegram alert delivery module.

Sends scanner reports and real-time alerts via Telegram Bot API.
"""

import logging

import requests

from scanner import config

logger = logging.getLogger(__name__)

TELEGRAM_API_URL = "https://api.telegram.org/bot{token}/sendMessage"


def is_configured() -> bool:
    """Check if Telegram bot credentials are set."""
    return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)


def send_message(text: str, parse_mode: str = "Markdown") -> bool:
    """
    Send a message via Telegram bot.

    Args:
        text: Message text (supports Markdown formatting).
        parse_mode: "Markdown" or "HTML".

    Returns:
        True if message was sent successfully, False otherwise.
    """
    if not is_configured():
        logger.warning(
            "Telegram not configured. Set TELEGRAM_BOT_TOKEN and "
            "TELEGRAM_CHAT_ID in .env"
        )
        return False

    url = TELEGRAM_API_URL.format(token=config.TELEGRAM_BOT_TOKEN)

    # Telegram messages have a 4096 character limit
    # Split long messages if needed
    chunks = _split_message(text, max_length=4000)

    success = True
    for chunk in chunks:
        try:
            resp = requests.post(
                url,
                json={
                    "chat_id": config.TELEGRAM_CHAT_ID,
                    "text": chunk,
                    "parse_mode": parse_mode,
                    "disable_web_page_preview": True,
                },
                timeout=30,
            )
            resp.raise_for_status()
            result = resp.json()
            if not result.get("ok"):
                logger.error("Telegram API error: %s", result)
                success = False
        except requests.exceptions.RequestException as e:
            logger.error("Failed to send Telegram message: %s", e)
            success = False

    return success


def send_alert(text: str) -> bool:
    """Send a plain-text alert (no Markdown parsing)."""
    return send_message(text, parse_mode="")


def _split_message(text: str, max_length: int = 4000) -> list[str]:
    """Split a message into chunks that fit within Telegram's limit."""
    if len(text) <= max_length:
        return [text]

    chunks = []
    lines = text.split("\n")
    current_chunk = ""

    for line in lines:
        if len(current_chunk) + len(line) + 1 > max_length:
            if current_chunk:
                chunks.append(current_chunk)
            current_chunk = line
        else:
            current_chunk = f"{current_chunk}\n{line}" if current_chunk else line

    if current_chunk:
        chunks.append(current_chunk)

    return chunks
