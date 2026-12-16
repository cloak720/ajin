"""
Business logic: connects the Queue, the BST and the database.

Flow of an order
    create_order  ->  saved in DB (Pending)  ->  Queue.enqueue
    process_next  ->  Queue.peek  ->  DB marked Processed
                  ->  Queue.dequeue  ->  BST.insert

The database write always happens first. Only after it commits are the
in-memory structures changed, so a failed write can never leave the
Queue/BST out of step with what is stored on disk.
"""

import random
import sqlite3
import threading
from datetime import datetime

import database as db
from data_structures import BinarySearchTree, Queue
from models import (STATUS_PROCESSED, Order, validate_order_input)

GENERATED_ID_RANGE = (10000, 99999)


class OrderError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class OrderManager:
    def __init__(self):
        self.queue = Queue()
        self.tree = BinarySearchTree()
        # Flask can serve requests on several threads; one lock keeps
        # the Queue, BST and database changing together
        self._lock = threading.Lock()
        self._load_from_database()

    # ------------------------------------------------------------------
    # startup
    # ------------------------------------------------------------------
    def _load_from_database(self):
        # pending orders go back into the queue in their original arrival order
        for row in db.fetch_pending_in_arrival_order():
            self.queue.enqueue(Order.from_row(row))

        # processed orders are re-inserted in the order they were processed,
        # which rebuilds exactly the same tree shape as before the restart
        for row in db.fetch_processed_in_insertion_order():
            order = Order.from_row(row)
            self.tree.insert(order.order_id, order)

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _id_exists(self, order_id):
        position, _, _ = self.queue.search(order_id)
        if position is not None:
            return True
        found, _ = self.tree.search(order_id)
        return found is not None

    def _generate_id(self):
        # random IDs keep the BST reasonably balanced; sequential IDs
        # processed in FIFO order would turn it into a straight line
        low, high = GENERATED_ID_RANGE
        for _ in range(1000):
            candidate = random.randint(low, high)
            if not self._id_exists(candidate):
                return candidate
        raise OrderError("Could not generate a free Order ID. Enter one manually.", 409)

    # ------------------------------------------------------------------
    # operations
    # ------------------------------------------------------------------
    def create_order(self, data):
        """Validate, store and ENQUEUE a new order. Returns (order, position)."""
        clean = validate_order_input(data)

        with self._lock:
            order_id = clean["order_id"]
            if order_id is None:
                order_id = self._generate_id()
            elif self._id_exists(order_id):
                raise OrderError(f"Order ID #{order_id} already exists.", 409)

            order = Order(
                order_id=order_id,
                customer_name=clean["customer_name"],
                product_name=clean["product_name"],
                quantity=clean["quantity"],
                total_amount=clean["total_amount"],
                created_at=_now(),
            )
            position = len(self.queue) + 1

            try:
                db.insert_order(
                    order, f"Order #{order_id} enqueued at position {position}"
                )
            except sqlite3.IntegrityError:
                raise OrderError(f"Order ID #{order_id} already exists.", 409)

            self.queue.enqueue(order)
            return order, position

    def process_next(self):
        """DEQUEUE the oldest order, mark it processed and INSERT it into the BST."""
        with self._lock:
            if self.queue.is_empty():
                raise OrderError("The queue is empty. There is no order to process.", 409)

            order = self.queue.peek()
            processed_at = _now()

            db.mark_processed(
                order.order_id,
                processed_at,
                f"Order #{order.order_id} dequeued and inserted into the BST",
            )

            # database committed - now update the structures
            self.queue.dequeue()
            order.status = STATUS_PROCESSED
            order.processed_at = processed_at
            self.tree.insert(order.order_id, order)
            return order

    def search(self, order_id):
        """Look in the Queue first (linear scan), then the BST (binary search)."""
        with self._lock:
            position, order, scanned = self.queue.search(order_id)
            if order is not None:
                return {
                    "found": True,
                    "location": "queue",
                    "order": order.to_dict(),
                    "queue_position": position,
                    "queue_scanned": scanned,
                    "bst_path": [],
                }

            order, path = self.tree.search(order_id)
            return {
                "found": order is not None,
                "location": "bst" if order is not None else None,
                "order": order.to_dict() if order is not None else None,
                "queue_position": None,
                "queue_scanned": scanned,
                "bst_path": path,
            }

    # ------------------------------------------------------------------
    # read models for the pages
    # ------------------------------------------------------------------
    def next_order(self):
        with self._lock:
            return self.queue.peek()

    def pending_orders(self):
        with self._lock:
            return self.queue.to_list()

    def processed_orders(self):
        """Processed orders in ascending Order ID, via inorder traversal."""
        with self._lock:
            return self.tree.inorder()

    def stats(self):
        with self._lock:
            pending = len(self.queue)
            processed = len(self.tree)
            revenue = 0.0
            for order in self.tree.inorder():
                revenue += order.total_amount
            pending_value = 0.0
            for order in self.queue.to_list():
                pending_value += order.total_amount
            return {
                "total_orders": pending + processed,
                "pending_orders": pending,
                "processed_orders": processed,
                "total_revenue": round(revenue, 2),
                "pending_value": round(pending_value, 2),
                "tree_height": self.tree.height(),
            }

    def dsa_state(self):
        """Snapshot of the live structures for the DSA Architecture page."""
        with self._lock:
            queue_items = self.queue.to_list()
            inorder_orders = self.tree.inorder()
            return {
                "queue": [
                    {
                        "order_id": o.order_id,
                        "customer_name": o.customer_name,
                        "total_amount": o.total_amount,
                        "created_at": o.created_at,
                    }
                    for o in queue_items
                ],
                "tree": self.tree.to_dict(),
                "inorder": [o.order_id for o in inorder_orders],
                "tree_size": len(self.tree),
                "tree_height": self.tree.height(),
                "root": self.tree.root.key if self.tree.root else None,
            }

    @staticmethod
    def all_orders(search_text="", status=""):
        return [Order.from_row(r) for r in db.fetch_orders(search_text, status)]

    @staticmethod
    def recent_orders(limit=6):
        return [Order.from_row(r) for r in db.fetch_recent_orders(limit)]

    @staticmethod
    def recent_activity(limit=10):
        return [dict(r) for r in db.fetch_activity(limit)]
