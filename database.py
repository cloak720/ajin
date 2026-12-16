"""
SQLite persistence layer.

The database is the permanent record of every order. The Queue and BST
are rebuilt from it each time the application starts:

  * queue_seq   - the order in which orders entered the queue
  * process_seq - the order in which orders were dequeued and inserted
                  into the BST (replaying this rebuilds the same tree shape)

Every write runs inside a transaction (`with conn:`), so an order is never
left half-saved if something fails part way.
"""

import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get(
    "ORDERFLOW_DB", os.path.join(BASE_DIR, "instance", "orderflow.db")
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id      INTEGER PRIMARY KEY,
    customer_name TEXT    NOT NULL,
    product_name  TEXT    NOT NULL,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    total_amount  REAL    NOT NULL CHECK (total_amount > 0),
    status        TEXT    NOT NULL CHECK (status IN ('Pending', 'Processed')),
    created_at    TEXT    NOT NULL,
    processed_at  TEXT,
    queue_seq     INTEGER NOT NULL UNIQUE,
    process_seq   INTEGER UNIQUE
);

CREATE TABLE IF NOT EXISTS activity (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL,
    action     TEXT    NOT NULL CHECK (action IN ('ENQUEUE', 'DEQUEUE')),
    message    TEXT    NOT NULL,
    created_at TEXT    NOT NULL
);
"""


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


# ---------- reads used to rebuild the data structures ----------

def fetch_pending_in_arrival_order():
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM orders WHERE status = 'Pending' ORDER BY queue_seq"
        ).fetchall()
    finally:
        conn.close()


def fetch_processed_in_insertion_order():
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM orders WHERE status = 'Processed' ORDER BY process_seq"
        ).fetchall()
    finally:
        conn.close()


# ---------- writes ----------

def insert_order(order, message):
    """Save a new pending order and its ENQUEUE activity in one transaction."""
    conn = get_connection()
    try:
        with conn:
            next_seq = conn.execute(
                "SELECT COALESCE(MAX(queue_seq), 0) + 1 FROM orders"
            ).fetchone()[0]
            conn.execute(
                """INSERT INTO orders (order_id, customer_name, product_name,
                       quantity, total_amount, status, created_at, queue_seq)
                   VALUES (?, ?, ?, ?, ?, 'Pending', ?, ?)""",
                (order.order_id, order.customer_name, order.product_name,
                 order.quantity, order.total_amount, order.created_at, next_seq),
            )
            conn.execute(
                "INSERT INTO activity (order_id, action, message, created_at) "
                "VALUES (?, 'ENQUEUE', ?, ?)",
                (order.order_id, message, order.created_at),
            )
    finally:
        conn.close()


def mark_processed(order_id, processed_at, message):
    """Mark a pending order as processed and log the DEQUEUE, atomically."""
    conn = get_connection()
    try:
        with conn:
            next_seq = conn.execute(
                "SELECT COALESCE(MAX(process_seq), 0) + 1 FROM orders"
            ).fetchone()[0]
            cur = conn.execute(
                """UPDATE orders
                      SET status = 'Processed', processed_at = ?, process_seq = ?
                    WHERE order_id = ? AND status = 'Pending'""",
                (processed_at, next_seq, order_id),
            )
            if cur.rowcount != 1:
                # raising inside `with conn` rolls the transaction back
                raise sqlite3.IntegrityError(
                    f"Order {order_id} is not pending in the database"
                )
            conn.execute(
                "INSERT INTO activity (order_id, action, message, created_at) "
                "VALUES (?, 'DEQUEUE', ?, ?)",
                (order_id, message, processed_at),
            )
    finally:
        conn.close()


# ---------- reads for listing pages ----------

def fetch_orders(search_text="", status=""):
    """All orders for the Orders page, newest first, with optional filters."""
    sql = "SELECT * FROM orders WHERE 1 = 1"
    params = []
    if status in ("Pending", "Processed"):
        sql += " AND status = ?"
        params.append(status)
    if search_text:
        like = f"%{search_text}%"
        sql += (" AND (customer_name LIKE ? OR product_name LIKE ?"
                " OR CAST(order_id AS TEXT) LIKE ?)")
        params.extend([like, like, like])
    sql += " ORDER BY queue_seq DESC"

    conn = get_connection()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def fetch_recent_orders(limit=6):
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM orders ORDER BY queue_seq DESC LIMIT ?", (limit,)
        ).fetchall()
    finally:
        conn.close()


def fetch_activity(limit=10):
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    finally:
        conn.close()
