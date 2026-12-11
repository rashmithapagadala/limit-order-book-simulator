"""Event-driven limit order book with strict price-time priority.

Prices are integer ticks to avoid floating-point price-key problems.
Sides are "buy" and "sell". A trade executes at the resting order's price.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from itertools import count


@dataclass
class Order:
    order_id: int
    side: str
    qty: int
    price: int | None = None          # None means market order
    owner: str = "external"
    remaining: int = field(init=False)
    seq: int = 0

    def __post_init__(self) -> None:
        if self.side not in {"buy", "sell"}:
            raise ValueError("side must be 'buy' or 'sell'")
        if self.qty <= 0:
            raise ValueError("qty must be positive")
        self.remaining = self.qty


@dataclass(frozen=True)
class Trade:
    price: int
    qty: int
    aggressor_id: int
    resting_id: int
    aggressor_side: str
    resting_owner: str
    aggressor_owner: str


class LimitOrderBook:
    def __init__(self) -> None:
        self.bids: dict[int, deque[Order]] = {}
        self.asks: dict[int, deque[Order]] = {}
        self.orders: dict[int, Order] = {}
        self._seq = count()

    @property
    def best_bid(self) -> int | None:
        return max(self.bids) if self.bids else None

    @property
    def best_ask(self) -> int | None:
        return min(self.asks) if self.asks else None

    def qty_at(self, side: str, price: int) -> int:
        book = self.bids if side == "buy" else self.asks
        return sum(o.remaining for o in book.get(price, ()))

    def queue_ahead(self, order_id: int) -> int | None:
        """Quantity ahead of a resting order at its price level."""
        order = self.orders.get(order_id)
        if order is None or order.price is None:
            return None
        book = self.bids if order.side == "buy" else self.asks
        ahead = 0
        for queued in book.get(order.price, ()):
            if queued.order_id == order_id:
                return ahead
            ahead += queued.remaining
        return None

    def add(self, order: Order) -> list[Trade]:
        order.seq = next(self._seq)
        trades: list[Trade] = []
        while order.remaining > 0:
            if order.side == "buy":
                best = self.best_ask
                if best is None or (order.price is not None and order.price < best):
                    break
                opposite = self.asks
            else:
                best = self.best_bid
                if best is None or (order.price is not None and order.price > best):
                    break
                opposite = self.bids

            queue = opposite[best]
            resting = queue[0]
            qty = min(order.remaining, resting.remaining)
            order.remaining -= qty
            resting.remaining -= qty
            trades.append(Trade(
                price=best, qty=qty,
                aggressor_id=order.order_id, resting_id=resting.order_id,
                aggressor_side=order.side,
                resting_owner=resting.owner, aggressor_owner=order.owner,
            ))
            if resting.remaining == 0:
                queue.popleft()
                self.orders.pop(resting.order_id, None)
                if not queue:
                    del opposite[best]

        if order.remaining > 0 and order.price is not None:
            book = self.bids if order.side == "buy" else self.asks
            book.setdefault(order.price, deque()).append(order)
            self.orders[order.order_id] = order
        return trades

    def cancel(self, order_id: int) -> bool:
        order = self.orders.pop(order_id, None)
        if order is None or order.price is None:
            return False
        book = self.bids if order.side == "buy" else self.asks
        queue = book.get(order.price)
        if not queue:
            return False
        kept = deque(o for o in queue if o.order_id != order_id)
        if kept:
            book[order.price] = kept
        else:
            del book[order.price]
        order.remaining = 0
        return True

    def snapshot(self, levels: int = 5) -> dict:
        return {
            "bids": [(p, self.qty_at("buy", p)) for p in sorted(self.bids, reverse=True)[:levels]],
            "asks": [(p, self.qty_at("sell", p)) for p in sorted(self.asks)[:levels]],
        }
