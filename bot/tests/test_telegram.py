import pytest
from unittest.mock import patch, MagicMock
import bot.config as cfg
from bot.data.models import Market, Side, TradeDecision
from bot.alerts.telegram import is_configured, send_trade_alert, send_message, _split_message


def _decision(side=Side.YES, executed=True, dry_run=True, edge=0.10):
    market = Market(
        condition_id="abc123",
        question="Will BTC be higher in 15 minutes?",
        yes_token_id="yes",
        no_token_id="no",
        end_date_iso="2026-06-06T12:00:00Z",
        yes_price=0.45,
        no_price=0.55,
    )
    return TradeDecision(
        market=market,
        composite_score=0.3,
        estimated_prob=0.60,
        implied_prob=0.45,
        edge=edge,
        side=side,
        stake_usd=25.0,
        executed=executed,
        dry_run=dry_run,
    )


def test_is_configured_false_when_empty(monkeypatch):
    monkeypatch.setattr(cfg, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(cfg, "TELEGRAM_CHAT_ID", "")
    assert is_configured() is False


def test_is_configured_true_when_set(monkeypatch):
    monkeypatch.setattr(cfg, "TELEGRAM_BOT_TOKEN", "tok123")
    monkeypatch.setattr(cfg, "TELEGRAM_CHAT_ID", "chat456")
    assert is_configured() is True


def test_send_trade_alert_no_side_returns_true():
    d = _decision(side=None)
    result = send_trade_alert(d)
    assert result is True


def test_send_trade_alert_not_configured_returns_true(monkeypatch):
    monkeypatch.setattr(cfg, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(cfg, "TELEGRAM_CHAT_ID", "")
    result = send_trade_alert(_decision())
    assert result is True


def test_send_message_calls_post(monkeypatch):
    monkeypatch.setattr(cfg, "TELEGRAM_BOT_TOKEN", "tok123")
    monkeypatch.setattr(cfg, "TELEGRAM_CHAT_ID",   "chat456")
    mock_resp = MagicMock()
    mock_resp.raise_for_status = lambda: None
    with patch("bot.alerts.telegram.requests.post", return_value=mock_resp) as mock_post:
        send_message("hello")
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args
        body = call_kwargs[1]["json"]
        assert body["text"] == "hello"
        assert body["chat_id"] == "chat456"


def test_split_message_short():
    assert _split_message("hi") == ["hi"]


def test_split_message_long():
    text = "x" * 9000
    chunks = _split_message(text)
    assert len(chunks) == 3
    assert all(len(c) <= 4000 for c in chunks)
    assert "".join(chunks) == text
