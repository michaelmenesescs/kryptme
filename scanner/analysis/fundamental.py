"""
Fundamental analysis module.

Scores development activity and assesses project health
based on GitHub metrics and market data.
"""

import logging
from typing import Optional

from scanner import config
from scanner.data.models import (
    CoinMarketData,
    FundamentalSignals,
    GitHubActivity,
)

logger = logging.getLogger(__name__)


def compute_dev_activity_score(activity: Optional[GitHubActivity]) -> float:
    """
    Compute a 0-10 development activity score based on GitHub metrics.

    Scoring breakdown (10 points total):
      - Commits in last 30d:  up to 3 points
      - Commits in last 90d:  up to 2 points
      - Active contributors 30d: up to 2 points
      - Recency of last commit: up to 2 points
      - Community (stars+forks): up to 1 point
    """
    if activity is None:
        return 0.0

    score = 0.0

    # Commits in last 30 days (0-3 points)
    # 50+ commits = full 3, scale linearly
    commits_30d = min(activity.total_commits_30d, 50)
    score += (commits_30d / 50) * 3.0

    # Commits in last 90 days (0-2 points)
    # 100+ commits = full 2
    commits_90d = min(activity.total_commits_90d, 100)
    score += (commits_90d / 100) * 2.0

    # Active contributors in 30d (0-2 points)
    # 10+ contributors = full 2
    contribs = min(activity.contributors_active_30d, 10)
    score += (contribs / 10) * 2.0

    # Recency (0-2 points)
    if activity.days_since_last_commit is not None:
        days = activity.days_since_last_commit
        if days <= 1:
            score += 2.0
        elif days <= 7:
            score += 1.5
        elif days <= 30:
            score += 1.0
        elif days <= 90:
            score += 0.5
        # > 90 days: 0 points

    # Community signal (0-1 point)
    community = activity.stars + activity.forks
    if community >= 5000:
        score += 1.0
    elif community >= 1000:
        score += 0.7
    elif community >= 200:
        score += 0.4
    elif community >= 50:
        score += 0.2

    return round(min(score, 10.0), 1)


def is_project_dead(activity: Optional[GitHubActivity]) -> bool:
    """Determine if a project appears abandoned."""
    if activity is None:
        return False  # can't determine, don't flag

    if activity.days_since_last_commit is None:
        return False

    return activity.days_since_last_commit >= config.GITHUB_INACTIVE_DAYS


def analyze(
    coin_id: str,
    market_data: CoinMarketData,
    github_activity: Optional[GitHubActivity],
) -> FundamentalSignals:
    """
    Run fundamental analysis on a coin.
    Returns FundamentalSignals with dev activity score and liquidity metrics.
    """
    signals = FundamentalSignals(coin_id=coin_id)

    # Development activity
    signals.dev_activity_score = compute_dev_activity_score(github_activity)
    signals.is_dev_dead = is_project_dead(github_activity)

    if github_activity and github_activity.days_since_last_commit is not None:
        signals.days_since_last_commit = github_activity.days_since_last_commit

    # Liquidity ratio: market_cap / daily_volume
    # Lower ratio = more liquid relative to size
    if market_data.total_volume > 0:
        signals.liquidity_ratio = round(
            market_data.market_cap / market_data.total_volume, 2
        )
    else:
        signals.liquidity_ratio = float("inf")

    # Volume adequacy check
    signals.volume_adequate = (
        market_data.total_volume >= config.MIN_DAILY_VOLUME_USD
    )

    return signals
