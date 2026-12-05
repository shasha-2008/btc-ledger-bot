# Strategy

This bot trades ETH, SOL and RAY against BTC on 15-minute candles, one
decision per candle, and it only ever holds one position per asset at a time.

## Reading the market

For each asset it keeps the full history of closes (in pBTC) and compares a
short moving average (last 8 closes, about 2 hours) with a long one (last 32
closes, about 8 hours). Nothing is traded until 32 closes exist, so the
averages are real. A small dead band keeps it from churning on noise: the
short average must sit more than 0.2% above the long one to buy, and more
than 0.2% below it to sell on trend alone.

## Entries

When the short average is clearly above the long one and the bot holds
nothing in that asset, it buys with 30% of total holdings (cash plus all
positions at their latest closes). It never buys while an order for that
asset is still waiting to fill, and it never promises more cash than it has
once pending buys are reserved. After any filled trade it waits 4 steps
before trading that asset again, so fees do not eat the move.

## Exits

Risk comes first, before the trend signal. If a position's close falls to
94% of its entry price, the whole position is sold. If it rises to 112% of
its entry price, the whole position is sold too, banking the gain before the
trend turns. Otherwise, when the short average drops clearly below the long
one while holding, the position is sold in full.

## Why this shape

The score is final BTC times (1 - worst drawdown), so a big winning trade
that first suffers a deep dip scores badly. Small positions (30% per buy),
a tight stop-loss and taking profit early all trade a little upside for a
much smaller drawdown. The bot is deterministic: fixed windows, fixed
percentages, no randomness, no network, so its two graded runs agree.
