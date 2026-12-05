#!/usr/bin/env python3
"""BTC Ledger bot: trend-following on ETH, SOL and RAY priced in BTC.

The bot reads one JSON candle per line on stdin and answers each line with
exactly one JSON decision on stdout. It keeps a short and a long moving
average of each asset's closes (in pBTC). When the short average pulls
clearly above the long one it buys a slice of total holdings; when it falls
clearly below, or the position drops 6% under its entry price, it sells the
whole position. A position that rises 12% over its entry is also sold, to
bank the gain before the trend can turn. No randomness, no network, only the
standard library, so both runs of the grader see the same answers.
"""

import json
import sys

ASSETS = ("ETH", "SOL", "RAY")

# Moving-average windows, in 15-minute steps.
FAST_WINDOW = 8
SLOW_WINDOW = 32

BUY_PCT = 30          # percent of total holdings spent on a fresh buy
STOP_LOSS_PCT = 94    # sell everything if close <= 94% of entry price
TAKE_PROFIT_PCT = 112  # sell everything if close >= 112% of entry price
COOLDOWN_STEPS = 4    # steps to wait after a trade before trading again
FEE_NUM = 9970        # 0.3% fee: keep 9970/10000 of the traded value

SCALE = 10 ** 12      # pBTC per BTC, and 10^-12 units per asset unit

cash = SCALE                       # start: 1 BTC of paper money
qty = {a: 0 for a in ASSETS}       # position size per asset, in 10^-12 units
entry = {a: None for a in ASSETS}  # fill price (pBTC) of the open position
closes = {a: [] for a in ASSETS}   # close history per asset, in pBTC
last_close = {a: None for a in ASSETS}
pending = {a: None for a in ASSETS}  # ("buy", spend) or ("sell", qty)
step_no = {a: 0 for a in ASSETS}
last_trade = {a: -1000 for a in ASSETS}


def total_holdings():
    """BTC balance plus every position valued at its latest close."""
    total = cash
    for asset in ASSETS:
        if qty[asset] and last_close[asset] is not None:
            total += qty[asset] * last_close[asset] // SCALE
    return total


def reserved_buys():
    """BTC already promised to buys that have not filled yet."""
    reserved = 0
    for asset in ASSETS:
        order = pending[asset]
        if order is not None and order[0] == "buy":
            reserved += order[1]
    return reserved


def settle_fill(asset, open_price):
    """Fill the order decided on this asset's previous candle, at this open."""
    order = pending[asset]
    if order is None:
        return
    pending[asset] = None
    kind, value = order
    if kind == "buy":
        spend = value
        if spend > cash:
            return
        paid = spend * FEE_NUM // 10000
        bought = paid * SCALE // open_price
        if bought <= 0:
            return
        cash_before = cash
        old_qty = qty[asset]
        old_entry = entry[asset]
        qty[asset] = old_qty + bought
        if old_qty == 0:
            entry[asset] = open_price
        else:
            entry[asset] = (old_entry * old_qty + open_price * bought) // qty[asset]
        globals()["cash"] = cash_before - spend
        last_trade[asset] = step_no[asset]
    else:
        sold = value if value < qty[asset] else qty[asset]
        if sold <= 0:
            return
        proceeds = (sold * open_price // SCALE) * FEE_NUM // 10000
        qty[asset] -= sold
        if qty[asset] == 0:
            entry[asset] = None
        globals()["cash"] = cash + proceeds
        last_trade[asset] = step_no[asset]


def decide(asset, close_price):
    """One decision for this asset's candle. Returns a dict to print."""
    if pending[asset] is not None:
        return {"action": "hold"}
    history = closes[asset]
    if len(history) < SLOW_WINDOW:
        return {"action": "hold"}

    fast = sum(history[-FAST_WINDOW:]) // FAST_WINDOW
    slow = sum(history[-SLOW_WINDOW:]) // SLOW_WINDOW
    held = qty[asset]

    # Risk first: stop-loss and take-profit on an open position. These
    # ignore the cooldown, so a fresh position can still be cut quickly.
    if held and entry[asset] is not None:
        if close_price * 100 <= entry[asset] * STOP_LOSS_PCT:
            return sell_all(asset, close_price)
        if close_price * 100 >= entry[asset] * TAKE_PROFIT_PCT:
            return sell_all(asset, close_price)

    # Trend: short average clearly above the long one -> buy when flat.
    # The cooldown only gates new buys, never an exit.
    if held == 0 and fast * 1000 > slow * 1002:
        if step_no[asset] - last_trade[asset] < COOLDOWN_STEPS:
            return {"action": "hold"}
        holdings = total_holdings()
        spend = holdings * BUY_PCT // 100
        if spend > 0 and spend <= cash - reserved_buys():
            pending[asset] = ("buy", spend)
            return {"action": "buy", "pct": BUY_PCT}

    # Trend turned down while holding -> sell everything.
    if held and fast * 1000 < slow * 998:
        return sell_all(asset, close_price)

    return {"action": "hold"}


def sell_all(asset, close_price):
    """Decide a sell that closes the whole position, if it is worth anything."""
    holdings = total_holdings()
    amount = holdings * 100 // 100
    sell_qty = amount * SCALE // close_price if close_price else 0
    if sell_qty <= 0 or qty[asset] <= 0:
        return {"action": "hold"}
    if sell_qty > qty[asset]:
        sell_qty = qty[asset]
    pending[asset] = ("sell", sell_qty)
    return {"action": "sell", "pct": 100}


def main():
    global cash
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            candle = json.loads(line)
            asset = candle["asset"]
            open_price = int(candle["open"])
            close_price = int(candle["close"])
        except (ValueError, KeyError, TypeError):
            out.write(json.dumps({"action": "hold"}) + "\n")
            out.flush()
            continue
        if asset not in ASSETS:
            out.write(json.dumps({"action": "hold"}) + "\n")
            out.flush()
            continue

        # A pending order for this asset fills at this candle's open.
        settle_fill(asset, open_price)

        step_no[asset] += 1
        closes[asset].append(close_price)
        last_close[asset] = close_price

        answer = decide(asset, close_price)
        out.write(json.dumps(answer) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
