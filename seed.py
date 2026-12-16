"""
Optional: load a set of sample orders for a demonstration.

    python seed.py

Orders are created and processed through the real OrderManager, exactly
as if they had been entered in the website, so the Queue, BST and
database all stay consistent. Only runs on an empty database.
"""

import database
from order_manager import OrderManager

SAMPLE_ORDERS = [
    ("52418", "Aarav Mehta", "Mechanical Keyboard", 1, 4599.00),
    ("31207", "Diya Nair", "Noise Cancelling Headphones", 1, 8999.00),
    ("74850", "Rohan Iyer", "USB-C Hub 7-in-1", 2, 3198.00),
    ("26633", "Ananya Gupta", "Ergonomic Office Chair", 1, 12499.00),
    ("44091", "Kabir Singh", "27-inch Monitor", 1, 17999.00),
    ("63572", "Meera Pillai", "Wireless Mouse", 3, 2697.00),
    ("88314", "Vivaan Joshi", "Laptop Stand", 1, 1799.00),
    ("15926", "Ishita Rao", "Portable SSD 1TB", 1, 7499.00),
    ("69040", "Arjun Menon", "Webcam 1080p", 1, 3299.00),
    ("37781", "Sara Thomas", "Desk Lamp LED", 2, 2398.00),
    ("81265", "Nikhil Das", "Bluetooth Speaker", 1, 3999.00),
    ("47503", "Priya Kulkarni", "Smartwatch", 1, 9499.00),
]
PROCESS_COUNT = 8


def main():
    database.init_db()
    manager = OrderManager()
    if len(manager.queue) or len(manager.tree):
        print("Database already has orders - nothing added.")
        return

    for order_id, name, product, qty, amount in SAMPLE_ORDERS:
        manager.create_order({
            "order_id": order_id, "customer_name": name, "product_name": product,
            "quantity": str(qty), "total_amount": str(amount),
        })
    for _ in range(PROCESS_COUNT):
        manager.process_next()

    stats = manager.stats()
    print(f"Added {stats['total_orders']} orders: {stats['processed_orders']} processed "
          f"(BST height {stats['tree_height']}), {stats['pending_orders']} pending.")


if __name__ == "__main__":
    main()
