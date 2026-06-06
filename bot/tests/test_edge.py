import pytest
import bot.config as cfg
from bot.data.models import (
    CompositeSignal, Market, Side,
    OrderBookSignal, FundingSignal, LiquidationSignal, NewsSignal,
)
from bot.strategy.edge import score_to_prob, quarter_kelly_stake, evaluate_market


def _composite(score: float) -> CompositeSignal:
    ob   = OrderBookSignal(raw_value=0, bid_depth_usd=0, ask_depth_usd=0)
    fund = FundingSignal(raw_value=0, funding_rate=0, open_interest_usd=0, oi_change_pct=0)
    liq  = LiquidationSignal(raw_value=0, long_liq_usd=0, short_liq_usd=0)
    news = NewsSignal(raw_value=0, bullish_count=0, bearish_count=0, neutral_count=0)
    return CompositeSignal(score=score, orderbook=ob, funding=fund, liquidation=liq, news=news)


def _market(yes_price: float, no_price: float) -> Market:
    return Market(
        condition_id="test1234",
        question="Will BTC be higher in 15 min?",
        yes_token_id="yes_tok",
        no_token_id="no_tok",
        end_date_iso="2026-06-06T12:00:00Z",
        yes_price=yes_price,
        no_price=no_price,
    )


# --- score_to_prob ---

def test_score_zero_gives_half():
    assert score_to_prob(0.0) == pytest.approx(0.5)


def test_score_positive_one_gives_095():
    assert score_to_prob(1.0) == pytest.approx(0.95)


def test_score_negative_one_gives_005():
    assert score_to_prob(-1.0) == pytest.approx(0.05)


def test_score_clamped_below_zero():
    assert score_to_prob(-999) >= 0.05


def test_score_clamped_above_one():
    assert score_to_prob(999) <= 0.95


# --- quarter_kelly_stake ---

def test_kelly_positive_edge():
    # p=0.6, token priced at 0.45 → clear positive edge
    stake = quarter_kelly_stake(p=0.6, token_price=0.45, bankroll=1000.0)
    assert stake > 0


def test_kelly_no_edge_returns_zero():
    # p=0.4, token priced at 0.6 → negative edge
    stake = quarter_kelly_stake(p=0.4, token_price=0.6, bankroll=1000.0)
    assert stake == 0.0


def test_kelly_capped_at_max_stake(monkeypatch):
    monkeypatch.setattr(cfg, "MAX_STAKE_USD", 10.0)
    monkeypatch.setattr(cfg, "KELLY_FRACTION", 1.0)  # full Kelly to maximize
    stake = quarter_kelly_stake(p=0.99, token_price=0.01, bankroll=100_000.0)
    assert stake <= 10.0


def test_kelly_zero_on_invalid_price():
    assert quarter_kelly_stake(p=0.7, token_price=0.0,  bankroll=1000) == 0.0
    assert quarter_kelly_stake(p=0.7, token_price=1.0,  bankroll=1000) == 0.0
    assert quarter_kelly_stake(p=0.7, token_price=-0.1, bankroll=1000) == 0.0


# --- evaluate_market ---

def test_evaluate_strong_yes_signal(monkeypatch):
    monkeypatch.setattr(cfg, "EDGE_THRESHOLD", 0.05)
    # score=+0.5 → p_yes≈0.725, market says 0.45 → big edge
    decision = evaluate_market(_market(0.45, 0.55), _composite(0.5), 1000.0)
    assert decision.side == Side.YES
    assert decision.stake_usd > 0


def test_evaluate_strong_no_signal(monkeypatch):
    monkeypatch.setattr(cfg, "EDGE_THRESHOLD", 0.05)
    # score=-0.5 → p_yes≈0.275, p_no≈0.725, market's no_price=0.45 → big edge for NO
    decision = evaluate_market(_market(0.55, 0.45), _composite(-0.5), 1000.0)
    assert decision.side == Side.NO
    assert decision.stake_usd > 0


def test_evaluate_neutral_no_trade(monkeypatch):
    monkeypatch.setattr(cfg, "EDGE_THRESHOLD", 0.07)
    # score=0 → p_yes=0.5, market at 0.5/0.5 → zero edge
    decision = evaluate_market(_market(0.5, 0.5), _composite(0.0), 1000.0)
    assert decision.side is None
    assert decision.stake_usd == 0.0
