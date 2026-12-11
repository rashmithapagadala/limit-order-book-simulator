"""Synthetic order-flow simulation for passive quoting, queue position,
latency, and post-fill markouts.

This is deliberately *synthetic*: it is a controlled laboratory for market
microstructure mechanisms, not evidence about any real venue or instrument.

Adverse-selection mechanism: in each step a latent mid-price innovation is
drawn first. External market-order direction is correlated with that
innovation (informed flow), orders trade against resting quotes, and only
then does the mid price move. A passive quote that cannot be refreshed
quickly (latency) is therefore more likely to be picked off just before the
mid moves against it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .order_book import LimitOrderBook, Order

TICK = 0.01
START_MID_TICKS = 10_000  # $100.00


@dataclass
class Fill:
    step: int
    side: str
    price_ticks: int
    qty: int
    regime: str
    latency: int
    seed: int


def _record_strategy_trades(trades, step, regime, latency, seed, fills, state):
    for tr in trades:
        if "strategy" not in (tr.resting_owner, tr.aggressor_owner):
            continue
        if tr.aggressor_owner == "strategy":
            side = tr.aggressor_side
        else:
            side = "sell" if tr.aggressor_side == "buy" else "buy"
        fills.append(Fill(step, side, tr.price, tr.qty, regime, latency, seed))
        signed = tr.qty if side == "buy" else -tr.qty
        state["inventory"] += signed
        state["cash"] -= signed * tr.price * TICK


def run_scenario(seed: int = 0, latency: int = 0, steps: int = 30_000,
                 refresh_every: int = 40, quote_size: int = 10,
                 quote_offset: int = 1, markout_horizon: int = 100) -> dict:
    rng = np.random.default_rng(seed)
    book = LimitOrderBook()
    next_id = 1

    def new_order(side, qty, price=None, owner="external"):
        nonlocal next_id
        order = Order(next_id, side, int(qty), price, owner)
        next_id += 1
        return order

    mid = float(START_MID_TICKS)
    mids = np.empty(steps + markout_horizon + 1)
    fills: list[Fill] = []
    state = {"cash": 0.0, "inventory": 0}
    quoted_qty = 0
    queue_samples: list[int] = []
    strategy_ids: list[int] = []
    pending: list[tuple[int, float]] = []  # (execute_step, decision_mid)

    # Seed external liquidity around the starting mid.
    for offset in range(1, 6):
        book.add(new_order("buy", rng.integers(20, 61), START_MID_TICKS - offset))
        book.add(new_order("sell", rng.integers(20, 61), START_MID_TICKS + offset))

    def refresh(decision_mid: float, step: int, regime: str) -> None:
        nonlocal quoted_qty, strategy_ids
        for oid in strategy_ids:
            book.cancel(oid)
        strategy_ids = []
        centre = int(round(decision_mid))
        for side, price in (("buy", centre - quote_offset), ("sell", centre + quote_offset)):
            queue_samples.append(book.qty_at(side, price))
            order = new_order(side, quote_size, price, owner="strategy")
            trades = book.add(order)
            _record_strategy_trades(trades, step, regime, latency, seed, fills, state)
            if order.remaining > 0:
                strategy_ids.append(order.order_id)
            quoted_qty += quote_size

    for step in range(steps):
        # Alternating 5,000-step volatility regimes.
        regime = "high_vol" if (step // 5_000) % 2 else "low_vol"
        sigma = 0.16 if regime == "high_vol" else 0.04  # ticks per step
        innovation = rng.normal(0.0, sigma)

        # Execute any latency-delayed quote refresh decided earlier.
        due = [p for p in pending if p[0] <= step]
        pending = [p for p in pending if p[0] > step]
        for _, decision_mid in due:
            refresh(decision_mid, step, regime)
        if step % refresh_every == 0:
            if latency == 0:
                refresh(mid, step, regime)
            else:
                pending.append((step + latency, mid))

        centre = int(round(mid))
        # External participants cancel stale quotes that the mid has moved
        # through, or that are now far from the mid. Without this, old
        # external orders would be unrealistic free liquidity.
        if step % 5 == 0:
            for oid, order in list(book.orders.items()):
                if order.owner != "external" or order.price is None:
                    continue
                crossed_mid = (order.side == "buy" and order.price >= centre) or \
                              (order.side == "sell" and order.price <= centre)
                if crossed_mid or abs(order.price - centre) > 5:
                    book.cancel(oid)

        # External limit-order replenishment, capped per level so queues
        # stay in a plausible range instead of accumulating forever.
        if rng.random() < 0.90:
            side = "buy" if rng.random() < 0.5 else "sell"
            offset = int(rng.integers(1, 4))
            price = centre - offset if side == "buy" else centre + offset
            if book.qty_at(side, price) < 300:
                trades = book.add(new_order(side, rng.integers(10, 41), price))
                _record_strategy_trades(trades, step, regime, latency, seed, fills, state)

        # Informed market flow: direction correlated with the latent
        # innovation that is about to move the mid.
        if rng.random() < 0.12:
            p_buy = 0.5 + 0.45 * np.tanh(innovation / max(sigma, 1e-9))
            side = "buy" if rng.random() < p_buy else "sell"
            qty = int(rng.geometric(1 / 12.0))
            trades = book.add(new_order(side, qty, None))
            _record_strategy_trades(trades, step, regime, latency, seed, fills, state)

        # Random external cancels.
        if rng.random() < 0.08 and book.orders:
            oid = int(rng.choice(list(book.orders.keys())))
            if oid not in strategy_ids:
                book.cancel(oid)

        mid += innovation
        mids[step] = mid

    # Extend the mid path so every fill has a full markout horizon.
    sigma = 0.04
    for i in range(steps, len(mids)):
        mid += rng.normal(0.0, sigma)
        mids[i] = mid

    rows = []
    for f in fills:
        future_mid = mids[min(f.step + markout_horizon, len(mids) - 1)]
        signed_ticks = (future_mid - f.price_ticks) if f.side == "buy" else (f.price_ticks - future_mid)
        rows.append({
            "seed": f.seed, "latency": f.latency, "step": f.step, "side": f.side,
            "price": f.price_ticks * TICK, "qty": f.qty, "regime": f.regime,
            "markout_ticks": signed_ticks,
            "markout_bps": signed_ticks * TICK / (f.price_ticks * TICK) * 10_000,
        })
    fill_df = pd.DataFrame(rows)
    final_mid = mids[steps - 1] * TICK
    pnl = state["cash"] + state["inventory"] * final_mid
    filled_qty = int(fill_df["qty"].sum()) if len(fill_df) else 0
    return {
        "fills": fill_df,
        "summary": {
            "seed": seed, "latency": latency, "steps": steps,
            "quoted_qty": quoted_qty, "filled_qty": filled_qty,
            "fill_rate": filled_qty / quoted_qty if quoted_qty else 0.0,
            "n_fills": int(len(fill_df)),
            "avg_queue_ahead": float(np.mean(queue_samples)) if queue_samples else 0.0,
            "pnl": float(pnl), "final_inventory": int(state["inventory"]),
            "final_mid": float(final_mid),
        },
    }


def run_experiment(seeds=range(5), latencies=(0, 5, 20), **kwargs) -> tuple[pd.DataFrame, pd.DataFrame]:
    summaries, all_fills = [], []
    for latency in latencies:
        for seed in seeds:
            result = run_scenario(seed=seed, latency=latency, **kwargs)
            summaries.append(result["summary"])
            if len(result["fills"]):
                all_fills.append(result["fills"])
    return pd.DataFrame(summaries), pd.concat(all_fills, ignore_index=True)
