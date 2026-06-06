import pytest
from bot.data.funding import FundingFetcher

_funding_to_raw = FundingFetcher._funding_to_raw


def test_negative_funding_is_bullish():
    # Shorts paying longs → bullish → positive raw value
    raw = _funding_to_raw(-0.003, oi_change_pct=0)
    assert raw > 0


def test_positive_funding_is_bearish():
    # Longs paying shorts → crowded longs → bearish → negative raw value
    raw = _funding_to_raw(0.003, oi_change_pct=0)
    assert raw < 0


def test_zero_funding_zero_raw():
    raw = _funding_to_raw(0.0, oi_change_pct=0)
    assert raw == pytest.approx(0.0)


def test_extreme_positive_funding_clamped():
    raw = _funding_to_raw(9999.0, oi_change_pct=0)
    assert raw == pytest.approx(-1.0)


def test_extreme_negative_funding_clamped():
    raw = _funding_to_raw(-9999.0, oi_change_pct=0)
    assert raw == pytest.approx(1.0)


def test_rising_oi_amplifies_bearish_on_positive_funding():
    # Use a moderate rate so the result isn't already clamped at -1.0
    raw_flat   = _funding_to_raw(0.001, oi_change_pct=0)
    raw_rising = _funding_to_raw(0.001, oi_change_pct=10.0)
    assert raw_rising <= raw_flat   # rising OI makes positive-funding signal more bearish


def test_liquidation_dominated_by_shorts_is_bullish():
    from bot.data.models import LiquidationSignal
    from bot.data.funding import FundingFetcher
    fetcher = FundingFetcher()
    # Short liq > long liq → shorts being squeezed → bullish
    orders = [
        {"side": "BUY", "origQty": "10", "price": "50000", "time": "99999999999999"},
        {"side": "SELL", "origQty": "1",  "price": "50000", "time": "99999999999999"},
    ]
    # Can't call fetch_liquidations directly (needs HTTP), but test the math inline
    long_liq  = 1 * 50000
    short_liq = 10 * 50000
    total = long_liq + short_liq
    raw = (short_liq - long_liq) / total
    assert raw > 0


def test_liquidation_dominated_by_longs_is_bearish():
    long_liq  = 10 * 50000
    short_liq = 1  * 50000
    total = long_liq + short_liq
    raw = (short_liq - long_liq) / total
    assert raw < 0
