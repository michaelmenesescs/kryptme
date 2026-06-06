import logging
from bot import config
from bot.data.models import (
    CompositeSignal, OrderBookSignal, FundingSignal, LiquidationSignal, NewsSignal
)

logger = logging.getLogger(__name__)


def _validate_weights() -> None:
    total = (
        config.WEIGHT_ORDERBOOK
        + config.WEIGHT_FUNDING
        + config.WEIGHT_LIQUIDATIONS
        + config.WEIGHT_NEWS
    )
    if abs(total - 1.0) > 0.001:
        raise ValueError(
            f"Signal weights must sum to 1.0, got {total:.4f}. "
            "Check WEIGHT_* env vars."
        )


def aggregate(
    orderbook:   OrderBookSignal,
    funding:     FundingSignal,
    liquidation: LiquidationSignal,
    news:        NewsSignal,
) -> CompositeSignal:
    _validate_weights()

    score = (
        config.WEIGHT_ORDERBOOK    * orderbook.raw_value
        + config.WEIGHT_FUNDING    * funding.raw_value
        + config.WEIGHT_LIQUIDATIONS * liquidation.raw_value
        + config.WEIGHT_NEWS       * news.raw_value
    )
    score = max(-1.0, min(1.0, score))

    logger.info(
        "Signals  OB=%+.3f  FUND=%+.3f  LIQ=%+.3f  NEWS=%+.3f  → composite=%+.3f",
        orderbook.raw_value,
        funding.raw_value,
        liquidation.raw_value,
        news.raw_value,
        score,
    )

    return CompositeSignal(
        score=score,
        orderbook=orderbook,
        funding=funding,
        liquidation=liquidation,
        news=news,
    )
