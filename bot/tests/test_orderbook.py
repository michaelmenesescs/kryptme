import pytest
from bot.data.orderbook import OrderBookFetcher

_fetcher = OrderBookFetcher()


def _bids_asks(bid_price, bid_qty, ask_price, ask_qty):
    return (
        [[str(bid_price), str(bid_qty)]],
        [[str(ask_price), str(ask_qty)]],
    )


def test_equal_depth_near_zero():
    # Equal bid and ask depth → raw_value ≈ 0
    bids = [["50000", "1.0"]]
    asks = [["50001", "1.0"]]
    sig = _fetcher._compute_signal(bids, asks)
    assert sig.raw_value == pytest.approx(0.0, abs=0.01)


def test_dominant_bid_wall_positive():
    bids = [["50000", "10.0"]]
    asks = [["50001", "1.0"]]
    sig = _fetcher._compute_signal(bids, asks)
    assert sig.raw_value > 0


def test_dominant_ask_wall_negative():
    bids = [["50000", "1.0"]]
    asks = [["50001", "10.0"]]
    sig = _fetcher._compute_signal(bids, asks)
    assert sig.raw_value < 0


def test_empty_book_returns_zero():
    sig = _fetcher._compute_signal([], [])
    assert sig.raw_value == 0.0
    assert sig.bid_depth_usd == 0.0
    assert sig.ask_depth_usd == 0.0


def test_raw_value_clamped():
    bids = [["50000", "999999.0"]]
    asks = [["50001", "0.0001"]]
    sig = _fetcher._compute_signal(bids, asks)
    assert -1.0 <= sig.raw_value <= 1.0


def test_orders_far_from_mid_ignored():
    # Bid at 50000, ask at 50001 → mid≈50000.5, window=0.5%≈250
    # Far bid at 49000 (>250 from mid) should not count
    bids = [["50000", "1.0"], ["49000", "1000.0"]]
    asks = [["50001", "1.0"]]
    sig_with_far = _fetcher._compute_signal(bids, asks)
    bids_close   = [["50000", "1.0"]]
    sig_close    = _fetcher._compute_signal(bids_close, asks)
    # Far bid ignored → near-identical result
    assert sig_with_far.raw_value == pytest.approx(sig_close.raw_value, abs=0.01)
