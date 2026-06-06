# Kryptme — Polymarket BTC 15-min Trading Bot

Automated trading bot for Polymarket's Bitcoin 15-minute Up/Down markets.

Reads four microstructure signals every 60 seconds, computes a weighted composite score, and places a quarter-Kelly bet when the implied edge over Polymarket's odds exceeds a configurable threshold.

**Paper trading by default (`DRY_RUN=true`). Set `DRY_RUN=false` in `.env` to trade real USDC.**

---

## Signal stack

| Signal | Source | Weight |
|---|---|---|
| Order book imbalance | Binance REST (`/api/v3/depth`) | 35% |
| Funding rate + OI | Binance Futures REST | 25% |
| Liquidation flow (4h) | Binance Futures `allForceOrders` | 20% |
| News sentiment | CryptoPanic API | 20% |

Each signal normalises to `[-1, +1]`. The composite score maps to a `p(YES)` estimate via `0.5 + 0.45 * score`. A trade fires when `|our_prob − market_prob| > EDGE_THRESHOLD` (default 7%).

Position sizing uses quarter-Kelly with a hard cap at `MAX_STAKE_USD`.

---

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in at minimum: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
# For live trading also fill: POLY_* vars
```

---

## Usage

```bash
# Paper trade — one cycle then exit
python -m bot --once --dry-run

# Paper trade — continuous loop
python -m bot --dry-run

# Live trading (requires POLY_* env vars + DRY_RUN=false in .env)
python -m bot --bankroll 500
```

---

## Tests

```bash
pip install pytest
pytest bot/tests/ -v
```

---

## Architecture

```
bot/
├── config.py              # All settings via env vars
├── main.py                # Main loop + run_cycle()
├── data/
│   ├── models.py          # Dataclasses (Market, signals, TradeDecision)
│   ├── polymarket.py      # Gamma API — fetch active BTC markets
│   ├── orderbook.py       # Binance spot order book signal
│   ├── funding.py         # Funding rate + liquidation signals
│   └── news.py            # CryptoPanic sentiment signal
├── signals/
│   └── aggregator.py      # Weighted composite score
├── strategy/
│   └── edge.py            # Edge calculation + quarter-Kelly sizing
├── execution/
│   └── trader.py          # Polymarket CLOB order placement
└── alerts/
    └── telegram.py        # Trade alerts via Telegram Bot API
```

---

## Live trading prerequisites

Polymarket CLOB requires:
- A Polygon wallet with USDC
- API credentials from [docs.polymarket.com](https://docs.polymarket.com/#authentication)
- `eth-account` for EIP-712 order signing: `pip install eth-account`

---

Developed by Michael Meneses
