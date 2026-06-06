import logging
from typing import Optional
from bot import config
from bot.data.models import CompositeSignal, Market, Side, TradeDecision

logger = logging.getLogger(__name__)


def score_to_prob(composite_score: float) -> float:
    """
    Map composite score [-1, +1] to p(YES) probability.
    Linear mapping: score=0 → 0.50, score=+1 → 0.95, score=-1 → 0.05.
    Intentionally conservative — avoids extreme Kelly stakes from noisy signals.
    """
    p = 0.5 + 0.45 * composite_score
    return max(0.05, min(0.95, p))


def quarter_kelly_stake(p: float, token_price: float, bankroll: float) -> float:
    """
    Quarter-Kelly stake for a Polymarket binary market.

    In a prediction market, buying a token at price `token_price` pays $1 on win.
    Net odds b = (1 - token_price) / token_price.
    Kelly fraction f* = (p*b - q) / b.
    We apply KELLY_FRACTION (0.25 by default) to avoid overbetting on estimation error.
    """
    if token_price <= 0 or token_price >= 1:
        return 0.0
    q = 1.0 - p
    b = (1.0 - token_price) / token_price
    kelly_f = (p * b - q) / b
    if kelly_f <= 0:
        return 0.0
    raw_stake = config.KELLY_FRACTION * kelly_f * bankroll
    return round(min(raw_stake, config.MAX_STAKE_USD), 2)


def evaluate_market(
    market:   Market,
    signal:   CompositeSignal,
    bankroll: float,
) -> TradeDecision:
    """
    Compute edge for a single Polymarket market and size the trade.
    Returns a TradeDecision with side=None and stake=0 if no edge exists.
    """
    p_yes = score_to_prob(signal.score)
    p_no  = 1.0 - p_yes

    edge_yes = p_yes - market.yes_price
    edge_no  = p_no  - market.no_price

    best_edge: float
    side: Optional[Side]
    token_price: float

    if edge_yes >= edge_no and edge_yes >= config.EDGE_THRESHOLD:
        side        = Side.YES
        best_edge   = edge_yes
        token_price = market.yes_price
        our_p       = p_yes
    elif edge_no >= config.EDGE_THRESHOLD:
        side        = Side.NO
        best_edge   = edge_no
        token_price = market.no_price
        our_p       = p_no
    else:
        side      = None
        best_edge = max(edge_yes, edge_no)
        token_price = market.yes_price
        our_p     = p_yes

    stake = quarter_kelly_stake(our_p, token_price, bankroll) if side else 0.0

    logger.info(
        "Market %s | p_yes=%.3f | implied=%.3f/%.3f | edge=%.3f | side=%s | stake=$%.2f",
        market.condition_id[:8],
        p_yes,
        market.yes_price,
        market.no_price,
        best_edge,
        side.value if side else "none",
        stake,
    )

    return TradeDecision(
        market          = market,
        composite_score = signal.score,
        estimated_prob  = p_yes,
        implied_prob    = market.yes_price,
        edge            = best_edge,
        side            = side,
        stake_usd       = stake,
        dry_run         = config.DRY_RUN,
    )
