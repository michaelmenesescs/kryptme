"""Tests for the report generation module."""

from scanner.alerts.report import (
    generate_report,
    generate_telegram_summary,
    save_report,
)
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
        signals=["RSI oversold", "MACD bullish crossover"],
        daily_volume_usd=10_000_000,
        notes="Dev score: 7/10",
    )


class TestGenerateReport:
    def test_contains_sections(self):
        longs = [_make_opportunity(Direction.LONG, "BTC", 8)]
        shorts = [_make_opportunity(Direction.SHORT, "XYZ", 7)]
        watchlist = [
            WatchlistItem(
                coin_id="eth",
                symbol="ETH",
                name="Ethereum",
                reason="RSI approaching oversold",
            )
        ]

        report = generate_report(longs, shorts, watchlist, coins_scanned=100)

        assert "LONG SETUPS" in report
        assert "SHORT SETUPS" in report
        assert "WATCH LIST" in report
        assert "BTC" in report
        assert "XYZ" in report
        assert "ETH" in report
        assert "100" in report  # coins scanned

    def test_empty_report(self):
        report = generate_report([], [], [], coins_scanned=0)
        assert "No high-conviction long setups" in report
        assert "No high-conviction short setups" in report

    def test_report_has_entry_target_stop(self):
        longs = [_make_opportunity(Direction.LONG, "SOL", 9)]
        report = generate_report(longs, [], [])
        assert "Entry:" in report
        assert "Target:" in report
        assert "Stop:" in report


class TestGenerateTelegramSummary:
    def test_contains_opportunities(self):
        longs = [_make_opportunity(Direction.LONG, "BTC", 8)]
        shorts = [_make_opportunity(Direction.SHORT, "DOGE", 6)]

        summary = generate_telegram_summary(longs, shorts)
        assert "BTC" in summary
        assert "DOGE" in summary
        assert "LONG" in summary
        assert "SHORT" in summary

    def test_no_opportunities(self):
        summary = generate_telegram_summary([], [])
        assert "No high-conviction" in summary

    def test_under_4096_chars(self):
        longs = [_make_opportunity(Direction.LONG, f"C{i}", 8) for i in range(5)]
        shorts = [_make_opportunity(Direction.SHORT, f"S{i}", 7) for i in range(5)]
        summary = generate_telegram_summary(longs, shorts)
        assert len(summary) < 4096


class TestSaveReport:
    def test_saves_to_disk(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "scanner.alerts.report.config.REPORT_OUTPUT_DIR", str(tmp_path)
        )
        path = save_report("Test report content")
        assert path.endswith(".txt")
        with open(path) as f:
            assert f.read() == "Test report content"
