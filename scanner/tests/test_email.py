"""Tests for the email alert module and HTML report generation."""

from unittest.mock import MagicMock, patch

import pytest

from scanner.alerts.email_alert import is_configured, send_report
from scanner.alerts.report import generate_html_report
from scanner.data.models import (
    Direction,
    Opportunity,
    RiskLevel,
    TimeHorizon,
    WatchlistItem,
)


def _make_opportunity(direction: Direction, symbol: str, score: int) -> Opportunity:
    return Opportunity(
        coin_id=symbol.lower(),
        symbol=symbol,
        name=f"{symbol} Coin",
        direction=direction,
        conviction_score=score,
        risk_level=RiskLevel.MEDIUM,
        time_horizon=TimeHorizon.SWING,
        entry_price=100.0,
        target_price=130.0 if direction == Direction.LONG else 70.0,
        stop_loss=90.0 if direction == Direction.LONG else 110.0,
        signals=["RSI oversold", "MACD bullish crossover", "Volume spike"],
        daily_volume_usd=10_000_000,
        notes="Dev score: 7/10",
    )


class TestIsConfigured:
    def test_not_configured_by_default(self, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", False)
        assert is_configured() is False

    def test_configured_when_all_set(self, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", True)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_USER", "user@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PASSWORD", "pass123")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_TO", "recv@test.com")
        assert is_configured() is True

    def test_not_configured_missing_password(self, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", True)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_USER", "user@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PASSWORD", "")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_TO", "recv@test.com")
        assert is_configured() is False

    def test_not_configured_missing_recipient(self, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", True)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_USER", "user@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PASSWORD", "pass123")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_TO", "")
        assert is_configured() is False


class TestSendReport:
    def test_returns_false_when_not_configured(self, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", False)
        result = send_report("Test Subject", "<h1>Test</h1>")
        assert result is False

    @patch("scanner.alerts.email_alert.smtplib.SMTP")
    def test_sends_email_successfully(self, mock_smtp_cls, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", True)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_USER", "sender@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PASSWORD", "pass123")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_TO", "recv@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_FROM", "")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_HOST", "smtp.test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PORT", 587)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SUBJECT_PREFIX", "[Test]")

        mock_server = MagicMock()
        mock_smtp_cls.return_value.__enter__ = MagicMock(return_value=mock_server)
        mock_smtp_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = send_report("Daily Report", "<h1>Report</h1>", "Plain text")
        assert result is True

        mock_smtp_cls.assert_called_once_with("smtp.test.com", 587, timeout=30)
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("sender@test.com", "pass123")
        mock_server.sendmail.assert_called_once()

        # Verify recipient
        call_args = mock_server.sendmail.call_args
        assert call_args[0][0] == "sender@test.com"  # from
        assert call_args[0][1] == ["recv@test.com"]  # to

    @patch("scanner.alerts.email_alert.smtplib.SMTP")
    def test_sends_to_multiple_recipients(self, mock_smtp_cls, monkeypatch):
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", True)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_USER", "sender@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PASSWORD", "pass123")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_TO", "a@test.com, b@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_FROM", "custom@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_HOST", "smtp.test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PORT", 587)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SUBJECT_PREFIX", "[Test]")

        mock_server = MagicMock()
        mock_smtp_cls.return_value.__enter__ = MagicMock(return_value=mock_server)
        mock_smtp_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = send_report("Report", "<h1>HTML</h1>")
        assert result is True

        call_args = mock_server.sendmail.call_args
        assert call_args[0][0] == "custom@test.com"  # custom FROM
        assert call_args[0][1] == ["a@test.com", "b@test.com"]

    @patch("scanner.alerts.email_alert.smtplib.SMTP")
    def test_returns_false_on_smtp_error(self, mock_smtp_cls, monkeypatch):
        import smtplib

        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_ENABLED", True)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_USER", "sender@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PASSWORD", "pass123")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_TO", "recv@test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_FROM", "")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_HOST", "smtp.test.com")
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SMTP_PORT", 587)
        monkeypatch.setattr("scanner.alerts.email_alert.config.EMAIL_SUBJECT_PREFIX", "[Test]")

        mock_server = MagicMock()
        mock_server.sendmail.side_effect = smtplib.SMTPException("Connection failed")
        mock_smtp_cls.return_value.__enter__ = MagicMock(return_value=mock_server)
        mock_smtp_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = send_report("Report", "<h1>HTML</h1>")
        assert result is False


class TestGenerateHTMLReport:
    def test_generates_valid_html(self):
        longs = [_make_opportunity(Direction.LONG, "BTC", 8)]
        shorts = [_make_opportunity(Direction.SHORT, "XYZ", 7)]
        watchlist = [
            WatchlistItem(
                coin_id="eth", symbol="ETH", name="Ethereum",
                reason="RSI approaching oversold",
            )
        ]

        html = generate_html_report(longs, shorts, watchlist, coins_scanned=100)

        assert "<!DOCTYPE html>" in html
        assert "BTC" in html
        assert "XYZ" in html
        assert "ETH" in html
        assert "Long Setups" in html
        assert "Short Setups" in html
        assert "Watch List" in html
        assert "</html>" in html

    def test_empty_report(self):
        html = generate_html_report([], [], [], coins_scanned=0)
        assert "No setups found today" in html

    def test_contains_price_levels(self):
        longs = [_make_opportunity(Direction.LONG, "SOL", 9)]
        html = generate_html_report(longs, [], [])
        assert "Entry:" in html
        assert "Target:" in html
        assert "Stop:" in html

    def test_contains_signals(self):
        longs = [_make_opportunity(Direction.LONG, "AVAX", 8)]
        html = generate_html_report(longs, [], [])
        assert "RSI oversold" in html
        assert "MACD bullish crossover" in html

    def test_contains_risk_level(self):
        longs = [_make_opportunity(Direction.LONG, "DOT", 7)]
        html = generate_html_report(longs, [], [])
        assert "Medium" in html

    def test_contains_volume_info(self):
        longs = [_make_opportunity(Direction.LONG, "LINK", 8)]
        html = generate_html_report(longs, [], [])
        assert "$10.0M" in html

    def test_disclaimer_present(self):
        html = generate_html_report([], [], [])
        assert "not financial advice" in html
