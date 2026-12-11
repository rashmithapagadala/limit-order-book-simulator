import unittest

from src.order_book import LimitOrderBook, Order


class TestLimitOrderBook(unittest.TestCase):
    def test_price_priority_beats_time_priority(self):
        book = LimitOrderBook()
        book.add(Order(1, "sell", 10, price=101))
        book.add(Order(2, "sell", 10, price=100))  # later but better price
        trades = book.add(Order(3, "buy", 5, price=None))
        self.assertEqual([(t.price, t.resting_id, t.qty) for t in trades], [(100, 2, 5)])

    def test_time_priority_at_same_price_and_partial_fill(self):
        book = LimitOrderBook()
        book.add(Order(1, "sell", 10, price=100))
        book.add(Order(2, "sell", 10, price=100))
        trades = book.add(Order(3, "buy", 15, price=None))
        self.assertEqual([(t.resting_id, t.qty) for t in trades], [(1, 10), (2, 5)])
        self.assertEqual(book.qty_at("sell", 100), 5)
        self.assertEqual(book.queue_ahead(2), 0)

    def test_limit_order_rests_when_not_crossing_and_cancel_works(self):
        book = LimitOrderBook()
        book.add(Order(1, "sell", 10, price=102))
        trades = book.add(Order(2, "buy", 10, price=101))
        self.assertEqual(trades, [])
        self.assertEqual(book.best_bid, 101)
        self.assertTrue(book.cancel(2))
        self.assertIsNone(book.best_bid)
        self.assertFalse(book.cancel(2))

    def test_crossing_limit_executes_at_resting_price(self):
        book = LimitOrderBook()
        book.add(Order(1, "sell", 10, price=100))
        trades = book.add(Order(2, "buy", 4, price=103))
        self.assertEqual(trades[0].price, 100)
        self.assertEqual(book.qty_at("sell", 100), 6)


if __name__ == "__main__":
    unittest.main()
