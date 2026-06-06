import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

# --- Polymarket CLOB ---
POLY_API_KEY        = os.getenv("POLY_API_KEY", "")
POLY_API_SECRET     = os.getenv("POLY_API_SECRET", "")
POLY_API_PASSPHRASE = os.getenv("POLY_API_PASSPHRASE", "")
POLY_WALLET_ADDRESS = os.getenv("POLY_WALLET_ADDRESS", "")
POLY_CLOB_BASE_URL  = "https://clob.polymarket.com"
POLY_GAMMA_BASE_URL = "https://gamma-api.polymarket.com"

# --- Binance REST (public endpoints require no key for market data) ---
BINANCE_BASE_URL    = "https://api.binance.com"
BINANCE_FUTURES_URL = "https://fapi.binance.com"
BINANCE_API_KEY     = os.getenv("BINANCE_API_KEY", "")
BINANCE_API_SECRET  = os.getenv("BINANCE_API_SECRET", "")

# --- CryptoPanic ---
CRYPTOPANIC_API_KEY  = os.getenv("CRYPTOPANIC_API_KEY", "")
CRYPTOPANIC_BASE_URL = "https://cryptopanic.com/api/v1"

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID", "")

# --- Strategy ---
DRY_RUN               = os.getenv("DRY_RUN", "true").lower() in ("true", "1", "yes")
EDGE_THRESHOLD        = float(os.getenv("EDGE_THRESHOLD", "0.07"))
KELLY_FRACTION        = float(os.getenv("KELLY_FRACTION", "0.25"))
MAX_STAKE_USD         = float(os.getenv("MAX_STAKE_USD", "500.0"))
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))

# --- Signal weights (must sum to 1.0) ---
WEIGHT_ORDERBOOK     = float(os.getenv("WEIGHT_ORDERBOOK", "0.35"))
WEIGHT_FUNDING       = float(os.getenv("WEIGHT_FUNDING", "0.25"))
WEIGHT_LIQUIDATIONS  = float(os.getenv("WEIGHT_LIQUIDATIONS", "0.20"))
WEIGHT_NEWS          = float(os.getenv("WEIGHT_NEWS", "0.20"))

# --- Logging ---
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# --- Order book ---
ORDERBOOK_DEPTH_WINDOW_PCT = 0.005   # consider orders within 0.5% of spot as "walls"
ORDERBOOK_LIMIT            = 50      # number of depth levels to fetch

# --- Liquidation lookback ---
LIQUIDATION_LOOKBACK_HOURS = 4
