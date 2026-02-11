"""Tests for the fundamental analysis module."""

from datetime import datetime, timezone

from scanner.analysis.fundamental import (
    analyze,
    compute_dev_activity_score,
    is_project_dead,
)
from scanner.data.models import CoinMarketData, GitHubActivity


class TestComputeDevActivityScore:
    def test_no_activity_returns_zero(self):
        assert compute_dev_activity_score(None) == 0.0

    def test_active_project_scores_high(self):
        activity = GitHubActivity(
            repo_url="https://github.com/test/test",
            total_commits_90d=100,
            total_commits_30d=50,
            contributors_active_30d=10,
            contributors_active_90d=15,
            last_commit_date=datetime.now(timezone.utc),
            days_since_last_commit=0,
            stars=5000,
            forks=1000,
        )
        score = compute_dev_activity_score(activity)
        assert score >= 8.0

    def test_dead_project_scores_low(self):
        activity = GitHubActivity(
            repo_url="https://github.com/test/dead",
            total_commits_90d=0,
            total_commits_30d=0,
            contributors_active_30d=0,
            contributors_active_90d=0,
            days_since_last_commit=365,
            stars=10,
            forks=2,
        )
        score = compute_dev_activity_score(activity)
        assert score < 1.0

    def test_moderate_activity(self):
        activity = GitHubActivity(
            repo_url="https://github.com/test/moderate",
            total_commits_90d=30,
            total_commits_30d=10,
            contributors_active_30d=3,
            contributors_active_90d=5,
            days_since_last_commit=15,
            stars=500,
            forks=50,
        )
        score = compute_dev_activity_score(activity)
        assert 3.0 <= score <= 7.0

    def test_score_capped_at_10(self):
        activity = GitHubActivity(
            repo_url="https://github.com/test/max",
            total_commits_90d=1000,
            total_commits_30d=500,
            contributors_active_30d=100,
            contributors_active_90d=200,
            days_since_last_commit=0,
            stars=100000,
            forks=50000,
        )
        score = compute_dev_activity_score(activity)
        assert score <= 10.0


class TestIsProjectDead:
    def test_none_activity_is_not_dead(self):
        assert is_project_dead(None) is False

    def test_recent_activity_not_dead(self):
        activity = GitHubActivity(
            repo_url="test", days_since_last_commit=30
        )
        assert is_project_dead(activity) is False

    def test_old_activity_is_dead(self):
        activity = GitHubActivity(
            repo_url="test", days_since_last_commit=200
        )
        assert is_project_dead(activity) is True

    def test_exactly_threshold_is_dead(self):
        activity = GitHubActivity(
            repo_url="test", days_since_last_commit=180
        )
        assert is_project_dead(activity) is True


class TestAnalyze:
    def test_basic_analysis(self):
        coin = CoinMarketData(
            id="test",
            symbol="TEST",
            name="Test",
            current_price=100.0,
            market_cap=1_000_000_000,
            total_volume=50_000_000,
            price_change_24h=1.0,
            price_change_percentage_24h=1.0,
        )
        activity = GitHubActivity(
            repo_url="test",
            total_commits_30d=20,
            total_commits_90d=60,
            days_since_last_commit=5,
            contributors_active_30d=5,
            contributors_active_90d=8,
            stars=1000,
            forks=200,
        )

        signals = analyze("test", coin, activity)
        assert signals.dev_activity_score > 0
        assert signals.is_dev_dead is False
        assert signals.liquidity_ratio is not None
        assert signals.volume_adequate is True

    def test_low_volume_flagged(self):
        coin = CoinMarketData(
            id="lowvol",
            symbol="LOW",
            name="Low Volume",
            current_price=1.0,
            market_cap=100_000,
            total_volume=10_000,
            price_change_24h=0.0,
            price_change_percentage_24h=0.0,
        )
        signals = analyze("lowvol", coin, None)
        assert signals.volume_adequate is False
