"""
Configuration for the Crypto Opportunity Scanner.

All settings can be overridden via environment variables or a .env file
placed in the scanner/ directory.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")


# --- API Keys ---
COINGECKO_API_URL = "https://api.coingecko.com/api/v3"
COINGECKO_API_KEY = os.getenv("COINGECKO_API_KEY", "")  # optional demo key
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")  # optional, raises rate limit
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
UW_API_KEY = os.getenv("UW_API_KEY", "")  # Unusual Whales API key

# --- Scanning Parameters ---
TOP_N_COINS = int(os.getenv("TOP_N_COINS", "200"))
MIN_DAILY_VOLUME_USD = float(os.getenv("MIN_DAILY_VOLUME_USD", "500000"))

# --- Technical Analysis ---
RSI_PERIOD = 14
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
ADX_PERIOD = 14
ADX_TREND_THRESHOLD = 25
VOLUME_SPIKE_MULTIPLIER = 2.0  # volume > 2x 30-day avg = spike

# --- Fundamental Analysis ---
GITHUB_INACTIVE_DAYS = 180  # no commits in 180 days = "dead" project
DEV_ACTIVITY_LOOKBACK_DAYS = 90

# --- Scoring ---
MAX_LONG_OPPORTUNITIES = 5
MAX_SHORT_OPPORTUNITIES = 5
MAX_WATCHLIST = 10
HIGH_CONVICTION_THRESHOLD = 8  # score >= 8 triggers real-time alert

# --- Options Flow (Unusual Whales) ---
UW_FLOW_ALERTS_LIMIT = int(os.getenv("UW_FLOW_ALERTS_LIMIT", "30"))
UW_MIN_PREMIUM = float(os.getenv("UW_MIN_PREMIUM", "50000"))  # $50k+ premium = notable
UW_INCLUDE_DARKPOOL = os.getenv("UW_INCLUDE_DARKPOOL", "true").lower() in ("true", "1", "yes")
UW_INCLUDE_CONGRESS = os.getenv("UW_INCLUDE_CONGRESS", "true").lower() in ("true", "1", "yes")
UW_INCLUDE_INSIDER = os.getenv("UW_INCLUDE_INSIDER", "true").lower() in ("true", "1", "yes")
MAX_OPTIONS_FLOW_ITEMS = int(os.getenv("MAX_OPTIONS_FLOW_ITEMS", "10"))
MAX_DARKPOOL_ITEMS = int(os.getenv("MAX_DARKPOOL_ITEMS", "10"))
MAX_CONGRESS_ITEMS = int(os.getenv("MAX_CONGRESS_ITEMS", "10"))

# --- Email ---
EMAIL_ENABLED = os.getenv("EMAIL_ENABLED", "false").lower() in ("true", "1", "yes")
EMAIL_SMTP_HOST = os.getenv("EMAIL_SMTP_HOST", "smtp.gmail.com")
EMAIL_SMTP_PORT = int(os.getenv("EMAIL_SMTP_PORT", "587"))
EMAIL_SMTP_USER = os.getenv("EMAIL_SMTP_USER", "")
EMAIL_SMTP_PASSWORD = os.getenv("EMAIL_SMTP_PASSWORD", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", "")  # defaults to SMTP_USER if empty
EMAIL_TO = os.getenv("EMAIL_TO", "")  # comma-separated list of recipients
EMAIL_SUBJECT_PREFIX = os.getenv("EMAIL_SUBJECT_PREFIX", "[CryptoScanner]")

# --- Report ---
REPORT_OUTPUT_DIR = os.getenv(
    "REPORT_OUTPUT_DIR", str(Path(__file__).parent / "reports")
)

# --- Schedule ---
SCAN_INTERVAL_HOURS = int(os.getenv("SCAN_INTERVAL_HOURS", "12"))
