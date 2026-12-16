"""
OrderFlow - E-Commerce Order Processing Simulator
Flask entry point: page routes and JSON API. Business logic lives in
order_manager.py; the Queue and BST live in data_structures.py.

Run:  python app.py   then open http://127.0.0.1:5000
"""

from datetime import datetime

from flask import Flask, jsonify, render_template, request

import database
from models import ValidationError
from order_manager import OrderError, OrderManager

app = Flask(__name__)
app.json.sort_keys = False

database.init_db()
manager = OrderManager()


# ---------------------------------------------------------------------
# template helpers
# ---------------------------------------------------------------------
@app.template_filter("inr")
def format_inr(value):
    """1234567.5 -> ₹12,34,567.50 (Indian digit grouping)."""
    value = float(value or 0)
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, last3 = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + last3
    return f"{sign}₹{whole}.{frac}"


@app.template_filter("dt")
def format_datetime(value, style="full"):
    if not value:
        return "—"
    moment = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    if style == "time":
        return moment.strftime("%H:%M")
    return moment.strftime("%d %b %Y, %H:%M")


@app.context_processor
def inject_globals():
    # live numbers shown in the sidebar
    return {
        "nav_queue_length": len(manager.queue),
        "nav_tree_size": len(manager.tree),
        "nav_tree_height": manager.tree.height(),
    }


# ---------------------------------------------------------------------
# pages
# ---------------------------------------------------------------------
@app.route("/")
def overview():
    return render_template(
        "dashboard.html",
        page="overview",
        stats=manager.stats(),
        recent_orders=manager.recent_orders(6),
        queue_preview=manager.pending_orders()[:5],
        next_order=manager.next_order(),
        activity=manager.recent_activity(8),
    )


@app.route("/orders")
def orders():
    search_text = request.args.get("q", "").strip()[:80]
    status = request.args.get("status", "")
    if status not in ("Pending", "Processed"):
        status = ""
    return render_template(
        "orders.html",
        page="orders",
        orders=manager.all_orders(search_text, status),
        q=search_text,
        status=status,
        stats=manager.stats(),
    )


@app.route("/queue")
def queue_page():
    pending = manager.pending_orders()
    return render_template(
        "queue.html",
        page="queue",
        pending=pending,
        next_order=pending[0] if pending else None,
        rear_order=pending[-1] if pending else None,
        stats=manager.stats(),
    )


@app.route("/processed")
def processed():
    return render_template(
        "processed.html",
        page="processed",
        orders=manager.processed_orders(),
        stats=manager.stats(),
    )


@app.route("/search")
def search_page():
    return render_template("search.html", page="search")


@app.route("/dsa")
def dsa():
    return render_template("dsa.html", page="dsa")


# ---------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------
@app.post("/api/orders")
def api_create_order():
    data = request.get_json(silent=True) or request.form
    order, position = manager.create_order(data)
    return jsonify({
        "message": f"Order #{order.order_id} placed and enqueued at position {position}.",
        "order": order.to_dict(),
        "queue_position": position,
    }), 201


@app.post("/api/queue/process")
def api_process_next():
    order = manager.process_next()
    return jsonify({
        "message": f"Order #{order.order_id} dequeued and inserted into the BST.",
        "order": order.to_dict(),
    })


@app.get("/api/queue/next")
def api_next_order():
    order = manager.next_order()
    if order is None:
        return jsonify({"error": "The queue is empty."}), 404
    return jsonify({"order": order.to_dict(), "queue_length": len(manager.queue)})


@app.get("/api/orders/<order_id>")
def api_search(order_id):
    if not order_id.isdigit():
        return jsonify({"error": "Order ID must be a whole number."}), 400
    return jsonify(manager.search(int(order_id)))


@app.get("/api/dsa/state")
def api_dsa_state():
    return jsonify(manager.dsa_state())


@app.get("/api/stats")
def api_stats():
    return jsonify(manager.stats())


# ---------------------------------------------------------------------
# errors
# ---------------------------------------------------------------------
@app.errorhandler(ValidationError)
def handle_validation(err):
    return jsonify({"error": str(err), "fields": err.fields}), 400


@app.errorhandler(OrderError)
def handle_order_error(err):
    return jsonify({"error": err.message}), err.status_code


@app.errorhandler(404)
def handle_not_found(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found."}), 404
    return render_template("base.html", page="", not_found=True), 404


@app.errorhandler(500)
def handle_server_error(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Something went wrong on the server. No changes were saved."}), 500
    return "Internal server error", 500


if __name__ == "__main__":
    app.run(debug=True)
