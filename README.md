# OrderFlow: E-Commerce Order Processing Simulator

An internal order-management web application that simulates how an online store receives,
processes and stores customer orders. Built as an MCA Data Structures and Algorithms
mini-project around two hand-written data structures:

| Data structure | Holds | Key operations |
|---|---|---|
| **Queue (FIFO)** | Pending orders | enqueue, dequeue, peek, display |
| **Binary Search Tree** | Processed orders, keyed by Order ID | insert, search, inorder traversal |

**Stack:** Python 3.11 · Flask · SQLite · HTML5 · CSS3 · vanilla JavaScript. No frontend
frameworks, no UI libraries.

---

## Running the project (VS Code)

1. Open the `ajin` folder in VS Code and open a terminal (`` Ctrl+` ``).
2. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
   (macOS/Linux: `source .venv/bin/activate`)
3. Install Flask:
   ```powershell
   pip install -r requirements.txt
   ```
4. *(Optional)* load 12 sample orders, 8 of them already processed:
   ```powershell
   python seed.py
   ```
5. Start the server:
   ```powershell
   python app.py
   ```
6. Open **http://127.0.0.1:5000** in a browser.

Run the automated tests with `python -m unittest tests -v`.

The database is created automatically at `instance/orderflow.db`. Delete that file to start
again from an empty system.

---

## Pages

| Page | What it shows |
|---|---|
| **Overview** | Total, pending and processed orders and total revenue (all computed from the live structures), recent orders, queue preview, next order to process, processing activity log |
| **Orders** | Every order on record with text search and a status filter. New orders are created from the **New order** button on any page |
| **Pending Queue** | Queue length, front and rear, every pending order with its position. **View next order** (peek) and **Process next order** (dequeue) |
| **Processed Orders** | Processed orders from a BST **inorder traversal**, in ascending Order ID with no sorting step |
| **Order Search** | Searches the queue, then the BST, and shows the full order plus a trace of how it was found (queue comparisons and the BST path) |
| **DSA Architecture** | Live drawing of the real Queue (FRONT/REAR, enqueue/dequeue) and the real BST, with node search and an animated inorder traversal |

---

## Architecture

```
ajin/
├── app.py              Flask routes and JSON API only
├── order_manager.py    Business logic: joins the Queue, BST and database
├── data_structures.py  Queue and BinarySearchTree, written from scratch
├── models.py           Order dataclass and input validation
├── database.py         SQLite schema, transactions, queries
├── seed.py             Optional sample data
├── tests.py            Unit and API tests
├── templates/          base layout + one template per page
└── static/
    ├── css/style.css   Hand-written design system
    └── js/app.js       Modals, API calls, toasts, Queue/BST visualisation
```

```
   Browser (HTML/CSS/JS)
          │  page requests + JSON API
          ▼
   app.py ── Flask routes ──► order_manager.py ──► data_structures.py
                                     │               (Queue, BST in memory)
                                     ▼
                               database.py ──► SQLite (instance/orderflow.db)
```

- **Routes stay thin.** `app.py` parses requests and renders responses; every rule lives in
  `OrderManager`.
- **SQLite is the permanent record**, while the Queue and BST are the working structures in
  memory. Each table row stores `queue_seq` (arrival order) and `process_seq` (processing
  order).
- **On startup** pending orders are enqueued again in `queue_seq` order, and processed orders
  are inserted into the BST again in `process_seq` order. Inserting the same keys in the same
  order rebuilds **exactly the same tree shape**, so the visualisation is unchanged by a restart.
- **Database first, memory second.** Creating or processing an order commits a SQLite
  transaction (the order row and its activity log entry together) *before* the Queue/BST are
  changed. If the write fails, nothing in memory changes, so the two can never disagree.
- **Thread safety.** A single lock in `OrderManager` makes each operation (check, write,
  update structures) atomic across Flask's request threads.

---

## The data structures

### Queue: `data_structures.Queue`

A Python list plus a `front` index.

```
index:     0      1      2      3
        [ 37781, 81265, 47503, 55870 ]
           ▲                      ▲
         FRONT                   REAR
     dequeue here            enqueue here
```

- `enqueue(order)` appends at the rear: **O(1)**
- `dequeue()` returns `items[front]` and moves `front` forward: **O(1)**. Nothing is shifted,
  unlike `list.pop(0)`, which is O(n). Spent slots are reclaimed once they outnumber live ones.
- `peek()` returns the front without removing it: **O(1)**
- `to_list()` returns orders front-to-rear for display: **O(n)**
- `search(order_id)` is a linear scan from the front: **O(n)**

Orders are therefore always processed in the order they were placed (FIFO).

### Binary Search Tree: `data_structures.BinarySearchTree`

Linked `BSTNode` objects (`key`, `value`, `left`, `right`). Key = Order ID.

```
              52418
            /       \
        31207        74850
        /   \        /    \
     26633 44091  63572  88314
      /              \
   15926            69040

Inorder (L → Root → R): 15926 26633 31207 44091 52418 63572 69040 74850 88314
```

- `insert(key, order)` walks down from the root, going left if smaller and right if larger, and
  attaches the node at the first empty spot. Duplicates are rejected.
- `search(key)` follows the same path and also returns every key compared, which the Search
  and DSA pages display.
- `inorder()` recursively visits left subtree, then node, then right subtree, which yields
  ascending Order IDs. The Processed Orders page and the revenue total both use it.
- `height()` and `to_dict()` support the statistics and the visualisation (the browser draws
  the tree from `to_dict()` output, not from a static picture).

**Why Order IDs are generated randomly.** Orders are processed in FIFO order. If IDs were
sequential (1001, 1002, …), every insert would go to the right and the BST would become a
linked chain with O(n) search. Random IDs (10000–99999) give a reasonably balanced tree with
average height ≈ log₂ n. Users may still enter their own ID, and duplicates are refused.

### Time complexity

| Operation | Structure | Average | Worst |
|---|---|---|---|
| Place order (enqueue) | Queue | O(1) | O(1) |
| Duplicate-ID check | Queue + BST | O(n + log m) | O(n + m) |
| Process next (dequeue + insert) | Queue + BST | O(log m) | O(m) |
| Peek next order | Queue | O(1) | O(1) |
| View pending | Queue | O(n) | O(n) |
| Search order | Queue then BST | O(n + log m) | O(n + m) |
| List processed (inorder) | BST | O(m) | O(m) |
| Revenue statistic | BST traversal | O(m) | O(m) |

*n = pending orders, m = processed orders. The worst case for the BST is a fully skewed tree.*

Space: O(n + m). Each order object lives in exactly one structure.

---

## Order lifecycle

```
New order form ──validate──► INSERT row (Pending) ──commit──► Queue.enqueue  (rear)
                                                                   │
                                          orders ahead are processed first (FIFO)
                                                                   │
"Process next" ──► Queue.peek ──► UPDATE row (Processed) ──commit──► Queue.dequeue (front)
                                                                   │
                                                              BST.insert (by Order ID)
                                                                   │
                                     Search: BST.search  ·  Processed list: BST.inorder
```

---

## Validation and error handling

- Every field is checked on the server: name characters and length, quantity 1–1000, amount
  > 0 with at most two decimals, Order ID 1–99999. The browser also checks before sending.
- Duplicate Order IDs are refused whether the existing order is pending or processed.
  SQLite's primary key is a second safeguard.
- Processing or peeking an empty queue returns a clear message instead of an error page.
- All API errors return JSON with a readable message, shown as a notification and, for form
  fields, inline under the field.

---

## Viva quick reference

- **Why a queue for incoming orders?** Fairness: the first customer to order is served first.
  Enqueue and dequeue are both O(1).
- **Why a BST for processed orders?** Fast lookup by Order ID (O(log n) on average) and sorted
  output for free via inorder traversal.
- **Where is FIFO visible?** The Pending Queue page: "Process next order" always removes
  position 1. On the DSA page, the FRONT cell leaves and a new node appears in the tree.
- **How does the tree survive a restart?** Processed orders are re-inserted in their original
  processing order (`process_seq`), which reproduces the identical shape.
- **What is the worst case?** IDs inserted in sorted order make a skewed tree (height = n).
  Random IDs avoid that in practice; self-balancing trees (AVL / Red-Black) would guarantee it
  but are outside this project's scope.
