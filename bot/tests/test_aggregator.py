import pytest
import bot.config as cfg
from bot.data.models import OrderBookSignal, FundingSignal, LiquidationSignal, NewsSignal
from bot.signals.aggregator import aggregate, _validate_weights


def _make_signals(ob=0.0, fund=0.0, liq=0.0, news=0.0):
    return (
        OrderBookSignal(raw_value=ob,   bid_depth_usd=0, ask_depth_usd=0),
        FundingSignal(raw_value=fund,   funding_rate=0, open_interest_usd=0, oi_change_pct=0),
        LiquidationSignal(raw_value=liq, long_liq_usd=0, short_liq_usd=0),
        NewsSignal(raw_value=news, bullish_count=0, bearish_count=0, neutral_count=0),
    )


def test_zero_signals_gives_zero_composite():
    ob, fund, liq, news = _make_signals()
    result = aggregate(ob, fund, liq, news)
    assert result.score == pytest.approx(0.0)


def test_all_positive_signals_give_positive_score():
    ob, fund, liq, news = _make_signals(ob=1.0, fund=1.0, liq=1.0, news=1.0)
    result = aggregate(ob, fund, liq, news)
    assert result.score == pytest.approx(1.0)


def test_all_negative_signals_give_negative_score():
    ob, fund, liq, news = _make_signals(ob=-1.0, fund=-1.0, liq=-1.0, news=-1.0)
    result = aggregate(ob, fund, liq, news)
    assert result.score == pytest.approx(-1.0)


def test_clamping():
    # Normally weighted sum can't exceed 1 when weights sum to 1 and values are [-1, +1]
    # But if weights don't sum to 1 somehow, clamping still protects
    ob, fund, liq, news = _make_signals(ob=0.9, fund=0.9, liq=0.9, news=0.9)
    result = aggregate(ob, fund, liq, news)
    assert -1.0 <= result.score <= 1.0


def test_weighted_mix():
    # Only orderbook signal set (+1), others zero
    ob, fund, liq, news = _make_signals(ob=1.0)
    result = aggregate(ob, fund, liq, news)
    assert result.score == pytest.approx(cfg.WEIGHT_ORDERBOOK)


def test_validate_weights_raises_on_bad_config(monkeypatch):
    monkeypatch.setattr(cfg, "WEIGHT_ORDERBOOK", 0.5)
    monkeypatch.setattr(cfg, "WEIGHT_FUNDING",   0.5)
    monkeypatch.setattr(cfg, "WEIGHT_LIQUIDATIONS", 0.5)
    monkeypatch.setattr(cfg, "WEIGHT_NEWS",      0.5)
    with pytest.raises(ValueError, match="sum to 1.0"):
        _validate_weights()


def test_composite_signal_carries_sub_signals():
    ob, fund, liq, news = _make_signals(ob=0.5, fund=-0.3)
    result = aggregate(ob, fund, liq, news)
    assert result.orderbook.raw_value == 0.5
    assert result.funding.raw_value == -0.3
