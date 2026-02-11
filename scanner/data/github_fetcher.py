"""
Fetches development activity metrics from GitHub.

Uses the CoinGecko coin metadata to discover GitHub repo URLs,
then queries the GitHub API for commit activity.
"""

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

from scanner import config
from scanner.data.models import GitHubActivity

logger = logging.getLogger(__name__)

# Known coin -> GitHub repo mappings for top projects.
# CoinGecko also provides repo URLs in coin detail endpoints.
KNOWN_REPOS: dict[str, str] = {
    "bitcoin": "bitcoin/bitcoin",
    "ethereum": "ethereum/go-ethereum",
    "solana": "solana-labs/solana",
    "cardano": "IntersectMBO/cardano-node",
    "polkadot": "paritytech/polkadot-sdk",
    "avalanche-2": "ava-labs/avalanchego",
    "chainlink": "smartcontractkit/chainlink",
    "polygon": "maticnetwork/bor",
    "uniswap": "Uniswap/v3-core",
    "aave": "aave/aave-v3-core",
    "arbitrum": "OffchainLabs/nitro",
    "optimism": "ethereum-optimism/optimism",
    "cosmos": "cosmos/cosmos-sdk",
    "near": "near/nearcore",
    "aptos": "aptos-labs/aptos-core",
    "sui": "MystenLabs/sui",
    "litecoin": "litecoin-project/litecoin",
    "dogecoin": "dogecoin/dogecoin",
    "ripple": "ripple/rippled",
    "stellar": "stellar/stellar-core",
}

_RATE_LIMIT_DELAY = 1.0  # delay between GitHub requests


class GitHubFetcher:
    """Fetches development activity from GitHub repositories."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers["Accept"] = "application/vnd.github.v3+json"
        if config.GITHUB_TOKEN:
            self.session.headers["Authorization"] = f"token {config.GITHUB_TOKEN}"

    def _get(self, url: str, params: Optional[dict] = None) -> dict | list:
        try:
            resp = self.session.get(url, params=params, timeout=30)
            if resp.status_code == 403:
                reset_at = resp.headers.get("X-RateLimit-Reset")
                if reset_at:
                    wait = max(int(reset_at) - int(time.time()), 1)
                    logger.warning("GitHub rate limited, waiting %ds...", wait)
                    time.sleep(min(wait, 120))
                    return self._get(url, params)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            logger.warning("GitHub API error for %s: %s", url, e)
            return {}

    def discover_repo(self, coin_id: str) -> Optional[str]:
        """
        Try to find the GitHub repo for a coin.
        Returns 'owner/repo' string or None.
        """
        if coin_id in KNOWN_REPOS:
            return KNOWN_REPOS[coin_id]

        # Try CoinGecko coin detail to find repo link
        try:
            resp = requests.get(
                f"{config.COINGECKO_API_URL}/coins/{coin_id}",
                params={
                    "localization": "false",
                    "tickers": "false",
                    "market_data": "false",
                    "community_data": "false",
                    "developer_data": "false",
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            repos = data.get("links", {}).get("repos_url", {}).get("github", [])
            for url in repos:
                if url and "github.com" in url:
                    parts = url.rstrip("/").split("github.com/")[-1].split("/")
                    if len(parts) >= 2:
                        return f"{parts[0]}/{parts[1]}"
        except Exception:
            pass

        return None

    def fetch_activity(self, coin_id: str) -> Optional[GitHubActivity]:
        """Fetch GitHub development activity for a coin."""
        repo_slug = self.discover_repo(coin_id)
        if not repo_slug:
            logger.debug("No GitHub repo found for %s", coin_id)
            return None

        time.sleep(_RATE_LIMIT_DELAY)

        base_url = f"https://api.github.com/repos/{repo_slug}"

        # Get repo metadata
        repo_data = self._get(base_url)
        if not repo_data or isinstance(repo_data, list):
            return None

        activity = GitHubActivity(
            repo_url=f"https://github.com/{repo_slug}",
            stars=repo_data.get("stargazers_count", 0),
            forks=repo_data.get("forks_count", 0),
            open_issues=repo_data.get("open_issues_count", 0),
        )

        # Get commit activity (last 90 days)
        now = datetime.now(timezone.utc)
        since_90d = (now - timedelta(days=90)).isoformat()
        since_30d = (now - timedelta(days=30)).isoformat()

        time.sleep(_RATE_LIMIT_DELAY)

        # Commits in last 90 days (paginated, get first page for count estimate)
        commits_90d = self._get(
            f"{base_url}/commits",
            params={"since": since_90d, "per_page": 100},
        )
        if isinstance(commits_90d, list):
            activity.total_commits_90d = len(commits_90d)

            # Count 30d commits from same data
            activity.total_commits_30d = sum(
                1
                for c in commits_90d
                if c.get("commit", {}).get("author", {}).get("date", "")
                >= since_30d[:10]
            )

            # Find last commit date
            if commits_90d:
                last_date_str = (
                    commits_90d[0]
                    .get("commit", {})
                    .get("author", {})
                    .get("date", "")
                )
                if last_date_str:
                    last_date = datetime.fromisoformat(
                        last_date_str.replace("Z", "+00:00")
                    )
                    activity.last_commit_date = last_date
                    activity.days_since_last_commit = (now - last_date).days

            # Unique contributors in 30d
            contributors_30d = set()
            contributors_90d = set()
            for c in commits_90d:
                author = c.get("author", {})
                author_login = author.get("login", "") if author else ""
                if author_login:
                    contributors_90d.add(author_login)
                    commit_date = (
                        c.get("commit", {}).get("author", {}).get("date", "")
                    )
                    if commit_date >= since_30d[:10]:
                        contributors_30d.add(author_login)
            activity.contributors_active_30d = len(contributors_30d)
            activity.contributors_active_90d = len(contributors_90d)
        else:
            # If we got no commits in 90d, check when the last commit was
            time.sleep(_RATE_LIMIT_DELAY)
            any_commits = self._get(
                f"{base_url}/commits", params={"per_page": 1}
            )
            if isinstance(any_commits, list) and any_commits:
                last_date_str = (
                    any_commits[0]
                    .get("commit", {})
                    .get("author", {})
                    .get("date", "")
                )
                if last_date_str:
                    last_date = datetime.fromisoformat(
                        last_date_str.replace("Z", "+00:00")
                    )
                    activity.last_commit_date = last_date
                    activity.days_since_last_commit = (now - last_date).days

        return activity

    def fetch_activity_batch(
        self, coin_ids: list[str]
    ) -> dict[str, Optional[GitHubActivity]]:
        """Fetch GitHub activity for multiple coins."""
        results = {}
        for i, coin_id in enumerate(coin_ids):
            logger.info(
                "Fetching GitHub activity %d/%d: %s",
                i + 1,
                len(coin_ids),
                coin_id,
            )
            try:
                results[coin_id] = self.fetch_activity(coin_id)
            except Exception as e:
                logger.warning(
                    "Failed to fetch GitHub data for %s: %s", coin_id, e
                )
                results[coin_id] = None
        return results
