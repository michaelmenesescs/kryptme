"""Tests for the options flow analysis module."""

import pytest

from scanner.analysis.options_flow import (
    FlowAlert,
    DarkPoolTrade,
    CongressTrade,
    InsiderTrade,
    MarketTide,
    OptionsSnapshot,
    analyze_flow_alerts,
    analyze_darkpool,
    analyze_congress_trades,
    analyze_insider_trades,
    analyze_market_tide,
    build_options_snapshot,
)


class TestAnalyzeFlowAlerts:
    def test_parses_basic_alert(self):
        raw = [
            {
                "ticker": "AAPL",
                "strike": 200,
                "expiry": "2026-04-18",
                "call_put": "call",
                "sentiment": "bullish",
                "premium": 150000,
                "volume": 5000,
                "open_interest": 12000,
            }
        ]
        alerts = analyze_flow_alerts(raw)
        assert len(alerts) == 1
        assert alerts[0].ticker == "AAPL"
        assert alerts[0].strike == 200.0
        assert alerts[0].call_put == "call"
        assert alerts[0].sentiment == "bullish"
        assert alerts[0].premium == 150000
        assert "AAPL" in alerts[0].description
        assert "Call" in alerts[0].description

    def test_sorts_by_premium_descending(self):
        raw = [
            {"ticker": "A", "premium": 10000, "call_put": "call"},
            {"ticker": "B", "premium": 500000, "call_put": "put"},
            {"ticker": "C", "premium": 100000, "call_put": "call"},
        ]
        alerts = analyze_flow_alerts(raw)
        assert alerts[0].ticker == "B"
        assert alerts[1].ticker == "C"
        assert alerts[2].ticker == "A"

    def test_empty_input(self):
        assert analyze_flow_alerts([]) == []

    def test_handles_missing_fields(self):
        raw = [{"ticker": "XYZ"}]
        alerts = analyze_flow_alerts(raw)
        assert len(alerts) == 1
        assert alerts[0].ticker == "XYZ"
        assert alerts[0].premium == 0.0

    def test_respects_limit(self, monkeypatch):
        monkeypatch.setattr("scanner.analysis.options_flow.config.MAX_OPTIONS_FLOW_ITEMS", 2)
        raw = [
            {"ticker": f"T{i}", "premium": i * 1000, "call_put": "call"}
            for i in range(10)
        ]
        alerts = analyze_flow_alerts(raw)
        assert len(alerts) == 2


class TestAnalyzeDarkpool:
    def test_parses_trade(self):
        raw = [{"ticker": "TSLA", "price": 250.50, "size": 10000}]
        trades = analyze_darkpool(raw)
        assert len(trades) == 1
        assert trades[0].ticker == "TSLA"
        assert trades[0].notional == 250.50 * 10000
        assert "TSLA" in trades[0].description

    def test_sorts_by_notional(self):
        raw = [
            {"ticker": "A", "price": 10, "size": 100},
            {"ticker": "B", "price": 500, "size": 10000},
            {"ticker": "C", "price": 100, "size": 1000},
        ]
        trades = analyze_darkpool(raw)
        assert trades[0].ticker == "B"

    def test_empty_input(self):
        assert analyze_darkpool([]) == []


class TestAnalyzeCongressTrades:
    def test_parses_purchase(self):
        raw = [
            {
                "politician": "Nancy Pelosi",
                "ticker": "NVDA",
                "transaction_type": "purchase",
                "amount": "$1,000,001 - $5,000,000",
                "date": "2026-03-15",
            }
        ]
        trades = analyze_congress_trades(raw)
        assert len(trades) == 1
        assert trades[0].politician == "Nancy Pelosi"
        assert trades[0].ticker == "NVDA"
        assert "bought" in trades[0].description

    def test_parses_sale(self):
        raw = [
            {
                "politician": "Dan Crenshaw",
                "ticker": "MSFT",
                "transaction_type": "sale",
                "amount": "$50,001 - $100,000",
                "date": "2026-03-10",
            }
        ]
        trades = analyze_congress_trades(raw)
        assert "sold" in trades[0].description

    def test_empty_input(self):
        assert analyze_congress_trades([]) == []


class TestAnalyzeInsiderTrades:
    def test_parses_insider(self):
        raw = [
            {
                "insider_name": "Tim Cook",
                "ticker": "AAPL",
                "transaction_type": "acquisition",
                "shares": 50000,
                "price": 200.0,
            }
        ]
        trades = analyze_insider_trades(raw)
        assert len(trades) == 1
        assert trades[0].insider_name == "Tim Cook"
        assert "bought" in trades[0].description
        assert "$10,000,000" in trades[0].description

    def test_empty_input(self):
        assert analyze_insider_trades([]) == []


class TestAnalyzeMarketTide:
    def test_bullish_tide(self):
        raw = {
            "call_premium": 8000000,
            "put_premium": 2000000,
            "call_volume": 500000,
            "put_volume": 200000,
        }
        tide = analyze_market_tide(raw)
        assert tide is not None
        assert tide.sentiment == "bullish"
        assert tide.put_call_ratio == 0.4

    def test_bearish_tide(self):
        raw = {
            "call_premium": 2000000,
            "put_premium": 8000000,
            "call_volume": 200000,
            "put_volume": 500000,
        }
        tide = analyze_market_tide(raw)
        assert tide.sentiment == "bearish"

    def test_neutral_tide(self):
        raw = {
            "call_premium": 5000000,
            "put_premium": 5000000,
            "call_volume": 300000,
            "put_volume": 300000,
        }
        tide = analyze_market_tide(raw)
        assert tide.sentiment == "neutral"

    def test_empty_input(self):
        assert analyze_market_tide({}) is None
        assert analyze_market_tide(None) is None


class TestBuildOptionsSnapshot:
    def test_builds_from_raw_data(self):
        raw = {
            "flow_alerts": [
                {"ticker": "SPY", "premium": 200000, "call_put": "call",
                 "sentiment": "bullish", "strike": 500, "expiry": "2026-04-18"}
            ],
            "darkpool": [
                {"ticker": "AAPL", "price": 200, "size": 5000}
            ],
            "congress": [
                {"politician": "Test Person", "ticker": "GOOG",
                 "transaction_type": "purchase", "amount": "$500k", "date": "2026-03-20"}
            ],
            "insider": [
                {"insider_name": "CEO", "ticker": "META",
                 "transaction_type": "acquisition", "shares": 1000, "price": 500}
            ],
            "market_tide": {
                "call_premium": 7000000,
                "put_premium": 3000000,
                "call_volume": 400000,
                "put_volume": 200000,
            },
            "earnings_premarket": [{"ticker": "NKE"}],
            "earnings_afterhours": [],
            "news": [{"headline": "Market rallies"}],
        }

        snapshot = build_options_snapshot(raw)
        assert isinstance(snapshot, OptionsSnapshot)
        assert len(snapshot.flow_alerts) == 1
        assert len(snapshot.darkpool_trades) == 1
        assert len(snapshot.congress_trades) == 1
        assert len(snapshot.insider_trades) == 1
        assert snapshot.market_tide is not None
        assert snapshot.market_tide.sentiment == "bullish"

    def test_empty_data(self):
        snapshot = build_options_snapshot({})
        assert len(snapshot.flow_alerts) == 0
        assert snapshot.market_tide is None

    def test_none_data(self):
        snapshot = build_options_snapshot(None)
        assert isinstance(snapshot, OptionsSnapshot)
