"""Tests for the Unusual Whales API fetcher."""

from unittest.mock import MagicMock, patch

import pytest

from scanner.data.unusual_whales import UnusualWhalesFetcher


class TestIsConfigured:
    def test_not_configured_without_key(self, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "")
        fetcher = UnusualWhalesFetcher()
        assert fetcher.is_configured() is False

    def test_configured_with_key(self, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "test-key-123")
        fetcher = UnusualWhalesFetcher()
        assert fetcher.is_configured() is True


class TestFetchMethods:
    def test_get_returns_empty_when_not_configured(self, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "")
        fetcher = UnusualWhalesFetcher()
        result = fetcher._get("/test")
        assert result == {}

    @patch("scanner.data.unusual_whales.requests.Session")
    def test_get_makes_request(self, mock_session_cls, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "test-key")
        monkeypatch.setattr("scanner.data.unusual_whales._RATE_LIMIT_DELAY", 0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [{"ticker": "SPY"}]}
        mock_resp.raise_for_status = MagicMock()

        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        fetcher = UnusualWhalesFetcher()
        fetcher.session = mock_session

        result = fetcher._get("/test-endpoint", params={"limit": 10})
        assert result == {"data": [{"ticker": "SPY"}]}
        mock_session.get.assert_called_once()

    @patch("scanner.data.unusual_whales.requests.Session")
    def test_get_handles_401(self, mock_session_cls, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "bad-key")
        monkeypatch.setattr("scanner.data.unusual_whales._RATE_LIMIT_DELAY", 0)

        mock_resp = MagicMock()
        mock_resp.status_code = 401

        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        fetcher = UnusualWhalesFetcher()
        fetcher.session = mock_session

        result = fetcher._get("/test")
        assert result == {}


class TestFetchFlowAlerts:
    @patch("scanner.data.unusual_whales.requests.Session")
    def test_returns_data_list(self, mock_session_cls, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "key")
        monkeypatch.setattr("scanner.data.unusual_whales._RATE_LIMIT_DELAY", 0)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [
                {"ticker": "AAPL", "premium": 100000, "sentiment": "bullish"}
            ]
        }
        mock_resp.raise_for_status = MagicMock()

        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp

        fetcher = UnusualWhalesFetcher()
        fetcher.session = mock_session

        alerts = fetcher.fetch_flow_alerts(limit=10)
        assert len(alerts) == 1
        assert alerts[0]["ticker"] == "AAPL"


class TestFetchMarketSnapshot:
    def test_returns_empty_when_not_configured(self, monkeypatch):
        monkeypatch.setattr("scanner.data.unusual_whales.config.UW_API_KEY", "")
        fetcher = UnusualWhalesFetcher()
        result = fetcher.fetch_market_snapshot()
        assert result == {}
