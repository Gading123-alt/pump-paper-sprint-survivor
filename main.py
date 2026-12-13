"""Dip-bounce paper trader for pump.fun bonding curves.

Backtested on the kit's dev window, chasing momentum bought local tops
and sniping launches bled fees; the least-bad alpha was buying a deep
dip (price under 45% of its peak) only after buyers returned in force
(buy flow at least 3x sell flow, price bouncing off the lookback) on a
coin with real SOL reserves behind it and a creator who has not sold.
Exits: take-profit, tight stop-loss, trailing stop after a real gain,
momentum death, creator sell, or a hard time stop. A separate tiny
guardrail sleeve paces 0.011 SOL round trips so the entry clears the
20-distinct-coin minimum without forcing the alpha sleeve to overtrade.
Deterministic: no clock, no randomness, dict order only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE = 500_000_000            # 0.50 SOL target stake (cap usually binds)
MIN_STAKE = 20_000_000         # 0.02 SOL floor (guardrail round trip is 0.01)
MIN_REAL = 15 * SOL            # real reserves needed before a coin is buyable
MAX_REAL = 80 * SOL            # past this the easy multiple is gone
MIN_AGE = 15                   # slots after creation before entry
MAX_AGE = 1800                 # slots after creation: entry window closes
MIN_BUYERS = 10                # distinct buyers seen
MIN_MOMENTUM = 1.15            # bounce: price vs ~200 slots ago
MAX_EXTENSION = 6.0            # price vs launch price ceiling
TAKE_PROFIT = 1.45
STOP_LOSS = 0.88
TRAIL_ARM = 1.3               # peak gain that arms the trailing stop
TRAIL_DROP = 0.78              # sell if price falls to this fraction of peak
TIME_STOP = 900                # slots held at most (~6 minutes)
WINDOW = 200                   # momentum lookback in slots
FLOW_MIN = SOL // 2            # buy flow inside the window
FLOW_RATIO = 3.0               # buy flow vs sell flow inside the window
PEAK_PRESS = 0.92              # entry price must be at least this x peak
DIP_MAX = 0.45                 # only buy deep dips below this x peak
# Guardrail sleeve: the final needs >=20 distinct round trips of >=0.01 SOL
# in six hours (~54k slots). Selective alpha trades are far rarer than
# that, so pace tiny 0.011 SOL round trips on the most liquid live coin;
# each costs roughly 0.0005 SOL in fees, cheap insurance for eligibility.
FINAL_SLOTS = 54_000
ROUND_TRIP_TARGET = 24
FILLER_STAKE = 11_000_000
FILLER_HOLD = 120              # slots before a filler position is closed
FILLER_GAP = 250               # minimum slots between filler entries


class Coin:
    __slots__ = ("born", "creator", "creator_sold", "buyers", "buy_vol",
                 "sell_vol", "hist", "peak", "bought_slot", "entry_price",
                 "decided", "sold_half")

    def __init__(self, slot, creator):
        self.born = slot
        self.creator = creator
        self.creator_sold = False
        self.buyers = set()
        self.buy_vol = 0
        self.sell_vol = 0
        self.hist = []          # (slot, price, buy_vol_cum, sell_vol_cum)
        self.peak = 0.0
        self.bought_slot = -1
        self.entry_price = 0.0
        self.decided = False
        self.sold_half = False


coins = {}
traded = set()
fillers = set()
start_slot = -1
last_filler_slot = -10**9


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def launch_price():
    # Every curve starts at 30 SOL virtual against 1.073e15 token units.
    return 30.0 * SOL / 1_073_000_000_000_000


def observe(state, batch):
    slot = batch["slot"]
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            if mint not in coins:
                coins[mint] = Coin(slot, e.get("creator"))
            continue
        coin = coins.get(mint)
        if coin is None:
            coin = coins[mint] = Coin(slot, e.get("creator"))
            coin.born = slot - MAX_AGE - 1  # unseen launch: never a fresh entry
        if kind != "TradeEvent":
            continue
        amount = int(e.get("quote_amount") or e.get("sol_amount") or 0)
        if e.get("is_buy"):
            coin.buy_vol += amount
            if len(coin.buyers) < 64:
                coin.buyers.add(e.get("user"))
        else:
            coin.sell_vol += amount
            if e.get("user") == coin.creator:
                coin.creator_sold = True
        p = price_of(state.curves.get(mint))
        if p > coin.peak:
            coin.peak = p
        hist = coin.hist
        if not hist or slot - hist[-1][0] >= 10:
            hist.append((slot, p, coin.buy_vol, coin.sell_vol))
            while len(hist) > 2 and slot - hist[0][0] > WINDOW + 60:
                hist.pop(0)


def window_stats(coin, slot):
    """Price and flow roughly WINDOW slots ago, or None if too young."""
    target = slot - WINDOW
    past = None
    for row in coin.hist:
        if row[0] <= target:
            past = row
        else:
            break
    if past is None:
        return None
    return past


def entry_signal(state, mint, coin, slot):
    curve = state.curves.get(mint)
    if curve is None or curve.complete or coin.creator_sold:
        return 0
    age = slot - coin.born
    if age < MIN_AGE or age > MAX_AGE:
        return 0
    real = curve.real_quote_reserves
    if real < MIN_REAL or real > MAX_REAL:
        return 0
    if len(coin.buyers) < MIN_BUYERS:
        return 0
    p = price_of(curve)
    if p <= 0 or p > launch_price() * MAX_EXTENSION:
        return 0
    past = window_stats(coin, slot)
    if past is None:
        if MIN_MOMENTUM > 1.0:
            return 0
        buy_flow, sell_flow = coin.buy_vol, coin.sell_vol
    else:
        if past[1] <= 0 or p < past[1] * MIN_MOMENTUM:
            return 0
        buy_flow = coin.buy_vol - past[2]
        sell_flow = coin.sell_vol - past[3]
    if buy_flow < FLOW_MIN or buy_flow < FLOW_RATIO * max(sell_flow, 1):
        return 0
    if DIP_MAX > 0:
        if coin.peak <= 0 or p > coin.peak * DIP_MAX:
            return 0
    elif p < coin.peak * PEAK_PRESS:
        return 0
    cap = state.max_buy_lamports(mint)
    stake = min(cap, STAKE)
    if stake < MIN_STAKE:
        return 0
    return stake


def exit_signal(state, mint, coin, slot):
    """Return fraction of the holding to sell (0, 0.5 or 1)."""
    holding = state.positions.get(mint)
    if holding is None or coin.entry_price <= 0:
        return 0
    curve = state.curves.get(mint)
    if curve is None or curve.complete:
        return 0
    p = price_of(curve)
    if p <= 0:
        return 0
    gain = p / coin.entry_price
    if mint in fillers and coin.bought_slot >= 0 \
            and slot - coin.bought_slot >= FILLER_HOLD:
        return 1
    if gain >= TAKE_PROFIT:
        return 1
    if gain <= STOP_LOSS:
        return 1
    peak_gain = coin.peak / coin.entry_price if coin.entry_price else 0
    if peak_gain >= TRAIL_ARM and p <= coin.peak * TRAIL_DROP:
        return 1
    if coin.bought_slot >= 0 and slot - coin.bought_slot >= TIME_STOP:
        return 1
    if coin.creator_sold and gain < 1.2:
        return 1
    past = window_stats(coin, slot)
    if past is not None and gain < 1.1:
        buy_flow = coin.buy_vol - past[2]
        sell_flow = coin.sell_vol - past[3]
        if sell_flow > 2 * max(buy_flow, 1) and sell_flow > SOL:
            return 1
    if gain >= 1.4 and not coin.sold_half:
        coin.sold_half = True
        return 0.5
    return 0


def filler_candidate(state, slot):
    """Most liquid live coin we have not traded, for a guardrail trip."""
    best = None
    best_real = 8 * SOL
    for mint, coin in coins.items():
        if mint in traded or mint in state.positions or coin.creator_sold:
            continue
        if slot - coin.born > 20000:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if curve.real_quote_reserves > best_real:
            best_real = curve.real_quote_reserves
            best = mint
    return best


def on_batch(state, batch):
    global start_slot, last_filler_slot
    slot = batch["slot"]
    if start_slot < 0:
        start_slot = slot
    observe(state, batch)
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    orders = []
    # Exits first: they free position slots and cash for new entries.
    for mint in list(state.positions):
        coin = coins.get(mint)
        if coin is None:
            continue
        if coin.entry_price <= 0:
            holding = state.positions[mint]
            if holding.token_amount > 0 and holding.cost_lamports > 0:
                coin.entry_price = holding.cost_lamports / holding.token_amount
                if coin.bought_slot < 0:
                    coin.bought_slot = slot
        frac = exit_signal(state, mint, coin, slot)
        if frac <= 0:
            continue
        tokens = state.positions[mint].token_amount
        amount = tokens if frac >= 1 else tokens // 2
        if amount <= 0 or len(orders) >= caps["max_orders_per_batch"]:
            continue
        orders.append({"side": "sell", "mint": mint, "token_amount": amount,
                       "max_slippage_bps": 2500})
        free -= tx
    slots = caps["max_open_positions"] - state.committed_position_count()
    if slots > 0:
        ranked = []
        for mint, coin in coins.items():
            if coin.decided or mint in state.positions or mint in traded:
                continue
            stake = entry_signal(state, mint, coin, slot)
            if stake > 0:
                ranked.append((-(coin.buy_vol - coin.sell_vol), mint, stake))
        ranked.sort()
        for _score, mint, stake in ranked:
            if slots <= 0 or len(orders) >= caps["max_orders_per_batch"]:
                break
            if free < stake + tx:
                continue
            coins[mint].decided = True
            traded.add(mint)
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": stake, "max_slippage_bps": 2500})
            free -= stake + tx
            slots -= 1
    # Guardrail pacing: keep distinct round trips on schedule for 20+.
    elapsed = slot - start_slot
    # Front-load: aim to bank the guardrail trips by 75% of the window,
    # because late-window candidate coins may be scarce.
    expected = ROUND_TRIP_TARGET * min(elapsed / (FINAL_SLOTS * 0.75), 1.0)
    if (slots > 0 and len(traded) < expected
            and slot - last_filler_slot >= FILLER_GAP
            and len(orders) < caps["max_orders_per_batch"]
            and free >= FILLER_STAKE + tx):
        mint = filler_candidate(state, slot)
        if mint is not None and state.max_buy_lamports(mint) >= FILLER_STAKE:
            coins[mint].decided = True
            traded.add(mint)
            fillers.add(mint)
            last_filler_slot = slot
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": FILLER_STAKE,
                           "max_slippage_bps": 2500})
            free -= FILLER_STAKE + tx
            slots -= 1
    # Prune dead coins so memory stays flat over six hours.
    if slot % 500 == 0:
        for mint in [m for m, c in coins.items()
                     if slot - c.born > 21000
                     and m not in state.positions]:
            del coins[mint]
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
