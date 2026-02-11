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

# --- Report ---
REPORT_OUTPUT_DIR = os.getenv(
    "REPORT_OUTPUT_DIR", str(Path(__file__).parent / "reports")
)

# --- Schedule ---
SCAN_INTERVAL_HOURS = int(os.getenv("SCAN_INTERVAL_HOURS", "12"))
