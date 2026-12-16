"""
Automated tests for OrderFlow.

    python -m unittest tests -v

Uses a throwaway SQLite file, so the real database is never touched.
"""

import os
import tempfile
import unittest

_tmp = tempfile.TemporaryDirectory()
os.environ["ORDERFLOW_DB"] = os.path.join(_tmp.name, "test.db")

import database  # noqa: E402
from data_structures import BinarySearchTree, Queue  # noqa: E402
from models import Order, ValidationError, validate_order_input  # noqa: E402
from order_manager import OrderError, OrderManager  # noqa: E402


def make_order(order_id):
    return Order(order_id, "Test Customer", "Item", 1, 100.0)


def order_data(order_id="", name="Asha Verma", product="Desk Lamp", qty="2", amount="1299.00"):
    return {"order_id": order_id, "customer_name": name, "product_name": product,
            "quantity": qty, "total_amount": amount}


class QueueTests(unittest.TestCase):
    def test_fifo_order(self):
        q = Queue()
        for i in (5, 1, 9):
            q.enqueue(make_order(i))
        self.assertEqual(q.peek().order_id, 5)
        self.assertEqual([q.dequeue().order_id for _ in range(3)], [5, 1, 9])
        self.assertTrue(q.is_empty())

    def test_empty_queue(self):
        q = Queue()
        self.assertIsNone(q.peek())
        self.assertEqual(len(q), 0)
        with self.assertRaises(IndexError):
            q.dequeue()

    def test_search_and_positions(self):
        q = Queue()
        for i in (10, 20, 30):
            q.enqueue(make_order(i))
        q.dequeue()
        position, item, scanned = q.search(30)
        self.assertEqual((position, item.order_id, scanned), (2, 30, 2))
        self.assertEqual(q.search(10)[1], None)

    def test_compaction_keeps_order(self):
        q = Queue()
        for i in range(100):
            q.enqueue(make_order(i))
        for i in range(60):
            self.assertEqual(q.dequeue().order_id, i)
        self.assertEqual([o.order_id for o in q.to_list()], list(range(60, 100)))
        self.assertEqual(q.rear().order_id, 99)


class BSTTests(unittest.TestCase):
    def setUp(self):
        self.tree = BinarySearchTree()
        for key in (50, 30, 70, 20, 40, 60, 80):
            self.tree.insert(key, make_order(key))

    def test_inorder_is_ascending(self):
        self.assertEqual([o.order_id for o in self.tree.inorder()],
                         [20, 30, 40, 50, 60, 70, 80])

    def test_search_path(self):
        found, path = self.tree.search(60)
        self.assertEqual(found.order_id, 60)
        self.assertEqual(path, [50, 70, 60])
        missing, path = self.tree.search(65)
        self.assertIsNone(missing)
        self.assertEqual(path, [50, 70, 60])

    def test_duplicates_rejected(self):
        self.assertFalse(self.tree.insert(40, make_order(40)))
        self.assertEqual(len(self.tree), 7)

    def test_shape(self):
        self.assertEqual(self.tree.height(), 3)
        d = self.tree.to_dict()
        self.assertEqual((d["key"], d["left"]["key"], d["right"]["key"]), (50, 30, 70))


class ValidationTests(unittest.TestCase):
    def test_valid(self):
        clean = validate_order_input(order_data(order_id="123"))
        self.assertEqual(clean["order_id"], 123)
        self.assertEqual(clean["quantity"], 2)

    def test_invalid_fields(self):
        with self.assertRaises(ValidationError) as ctx:
            validate_order_input(order_data(order_id="abc", name="1", product="",
                                            qty="0", amount="-5"))
        self.assertEqual(set(ctx.exception.fields),
                         {"order_id", "customer_name", "product_name", "quantity", "total_amount"})

    def test_amount_precision(self):
        with self.assertRaises(ValidationError):
            validate_order_input(order_data(amount="10.999"))


class ManagerTests(unittest.TestCase):
    def setUp(self):
        if os.path.exists(database.DB_PATH):
            os.remove(database.DB_PATH)
        database.init_db()
        self.m = OrderManager()

    def test_create_enqueues(self):
        order, position = self.m.create_order(order_data(order_id="500"))
        self.assertEqual((order.order_id, position), (500, 1))
        self.assertEqual(self.m.next_order().order_id, 500)

    def test_duplicate_id(self):
        self.m.create_order(order_data(order_id="500"))
        with self.assertRaises(OrderError):
            self.m.create_order(order_data(order_id="500"))
        self.m.process_next()
        with self.assertRaises(OrderError):  # still a duplicate once in the BST
            self.m.create_order(order_data(order_id="500"))

    def test_process_moves_to_bst_fifo(self):
        for i in ("300", "100", "200"):
            self.m.create_order(order_data(order_id=i))
        first = self.m.process_next()
        self.assertEqual(first.order_id, 300)  # first in, first out
        self.assertEqual(first.status, "Processed")
        self.assertEqual(len(self.m.queue), 2)
        self.m.process_next()
        self.assertEqual([o.order_id for o in self.m.processed_orders()], [100, 300])

    def test_empty_queue_processing(self):
        with self.assertRaises(OrderError):
            self.m.process_next()

    def test_search_both_structures(self):
        self.m.create_order(order_data(order_id="11"))
        self.m.create_order(order_data(order_id="22"))
        self.m.process_next()
        self.assertEqual(self.m.search(22)["location"], "queue")
        self.assertEqual(self.m.search(11)["location"], "bst")
        self.assertFalse(self.m.search(99)["found"])

    def test_stats(self):
        self.m.create_order(order_data(order_id="1", amount="100.50"))
        self.m.create_order(order_data(order_id="2", amount="200"))
        self.m.process_next()
        s = self.m.stats()
        self.assertEqual((s["total_orders"], s["pending_orders"], s["processed_orders"]), (2, 1, 1))
        self.assertAlmostEqual(s["total_revenue"], 100.50)

    def test_rebuild_after_restart(self):
        for i in ("50", "30", "70", "40", "90", "10"):
            self.m.create_order(order_data(order_id=i))
        for _ in range(4):
            self.m.process_next()
        before_tree = self.m.tree.to_dict()
        before_queue = [o.order_id for o in self.m.pending_orders()]

        restarted = OrderManager()  # loads from the same database
        self.assertEqual(restarted.tree.to_dict(), before_tree)
        self.assertEqual([o.order_id for o in restarted.pending_orders()], before_queue)
        self.assertEqual(before_queue, [90, 10])

    def test_generated_ids_are_unique(self):
        ids = {self.m.create_order(order_data())[0].order_id for _ in range(30)}
        self.assertEqual(len(ids), 30)


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.path.exists(database.DB_PATH):
            os.remove(database.DB_PATH)
        import app as app_module
        app_module.manager = OrderManager()
        cls.app_module = app_module
        cls.client = app_module.app.test_client()

    def test_flow_and_pages(self):
        c = self.client
        r = c.post("/api/orders", json=order_data(order_id="777"))
        self.assertEqual(r.status_code, 201)
        r = c.post("/api/orders", json=order_data(order_id="777"))
        self.assertEqual(r.status_code, 409)
        r = c.post("/api/orders", json=order_data(qty="x"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("quantity", r.get_json()["fields"])

        self.assertEqual(c.get("/api/queue/next").get_json()["order"]["order_id"], 777)
        self.assertEqual(c.post("/api/queue/process").status_code, 200)
        self.assertEqual(c.post("/api/queue/process").status_code, 409)
        self.assertEqual(c.get("/api/queue/next").status_code, 404)
        self.assertEqual(c.get("/api/orders/777").get_json()["location"], "bst")
        self.assertEqual(c.get("/api/orders/abc").status_code, 400)
        self.assertEqual(c.get("/api/dsa/state").get_json()["inorder"], [777])

        for url in ("/", "/orders", "/orders?status=Pending&q=asha", "/queue",
                    "/processed", "/search", "/dsa"):
            self.assertEqual(c.get(url).status_code, 200, url)
        self.assertEqual(c.get("/nope").status_code, 404)


if __name__ == "__main__":
    unittest.main()
