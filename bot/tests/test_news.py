import pytest
import bot.config as cfg
from bot.data.news import NewsFetcher

_fetcher = NewsFetcher()


def test_bullish_title_gives_positive_score():
    score = _fetcher._score_post("bitcoin surges to all-time high rally", {})
    assert score > 0


def test_bearish_title_gives_negative_score():
    score = _fetcher._score_post("bitcoin crash dump ban hack", {})
    assert score < 0


def test_neutral_title_gives_near_zero():
    score = _fetcher._score_post("bitcoin trading volume steady", {})
    assert -0.5 <= score <= 0.5


def test_keyword_detection_case_insensitive():
    score_lower = _fetcher._score_post("bitcoin surges", {})
    score_upper = _fetcher._score_post("Bitcoin SURGES", {})
    assert score_lower == pytest.approx(score_upper)


def test_votes_add_bullish_weight():
    no_votes    = _fetcher._score_post("bitcoin news", {})
    with_upvotes = _fetcher._score_post("bitcoin news", {"liked": 100, "disliked": 0})
    assert with_upvotes >= no_votes


def test_votes_add_bearish_weight():
    no_votes     = _fetcher._score_post("bitcoin news", {})
    with_downvotes = _fetcher._score_post("bitcoin news", {"liked": 0, "disliked": 100})
    assert with_downvotes <= no_votes


def test_missing_api_key_returns_neutral(monkeypatch):
    monkeypatch.setattr(cfg, "CRYPTOPANIC_API_KEY", "")
    sig = _fetcher.fetch()
    assert sig.raw_value == 0.0
    assert sig.bullish_count == 0
    assert sig.bearish_count == 0


def test_score_clamped_to_range():
    # All possible bullish keywords in one title
    title = " ".join([
        "surge rally all-time high ath bullish breakout adoption etf approval",
        "buy gain rise inflow accumulation upgrade institutional halving"
    ])
    score = _fetcher._score_post(title, {"liked": 1000, "disliked": 0})
    assert -1.0 <= score <= 1.0
