"""
The two data structures at the heart of OrderFlow, written from scratch.

    Queue              - pending orders, First In First Out
    BinarySearchTree   - processed orders, keyed by Order ID

Neither class uses collections.deque, sorted(), dictionaries for lookup,
or database queries to do its job.
"""

import sys

# inorder traversal is recursive; a very lopsided tree (e.g. IDs entered
# in strictly increasing order) can be deeper than Python's default limit
sys.setrecursionlimit(10000)


# =====================================================================
# QUEUE (FIFO)
# =====================================================================
class Queue:
    """A FIFO queue stored in a Python list plus a `front` index.

    enqueue -> append at the REAR                    O(1)
    dequeue -> take the item at FRONT, move FRONT on O(1)

    Moving an index instead of calling list.pop(0) means the remaining
    items never have to be shifted one place to the left.
    """

    def __init__(self):
        self._items = []
        self._front = 0  # index of the oldest item still in the queue

    def enqueue(self, item):
        self._items.append(item)

    def dequeue(self):
        if self.is_empty():
            raise IndexError("dequeue from an empty queue")

        item = self._items[self._front]
        self._items[self._front] = None  # drop the reference
        self._front += 1

        # tidy up: once the dead slots at the start outnumber the live
        # ones, copy the live part down so memory doesn't keep growing
        if self._front > 16 and self._front * 2 > len(self._items):
            self._items = self._items[self._front:]
            self._front = 0
        return item

    def peek(self):
        """The item that will be dequeued next, without removing it."""
        if self.is_empty():
            return None
        return self._items[self._front]

    def rear(self):
        """The most recently enqueued item."""
        if self.is_empty():
            return None
        return self._items[-1]

    def is_empty(self):
        return self._front == len(self._items)

    def __len__(self):
        return len(self._items) - self._front

    def to_list(self):
        """Items from FRONT to REAR, i.e. in processing order."""
        return self._items[self._front:]

    def search(self, order_id):
        """Linear scan from the front.
        Returns (position, item, comparisons); position is 1-based."""
        comparisons = 0
        for index in range(self._front, len(self._items)):
            comparisons += 1
            item = self._items[index]
            if item.order_id == order_id:
                return index - self._front + 1, item, comparisons
        return None, None, comparisons


# =====================================================================
# BINARY SEARCH TREE
# =====================================================================
class BSTNode:
    def __init__(self, key, value):
        self.key = key        # Order ID
        self.value = value    # the Order object
        self.left = None      # subtree of smaller keys
        self.right = None     # subtree of larger keys


class BinarySearchTree:
    """Processed orders keyed by Order ID.

    For every node: all keys in the left subtree are smaller and all
    keys in the right subtree are larger. That rule is what makes
    search fast and inorder traversal come out in ascending order.
    """

    def __init__(self):
        self.root = None
        self._size = 0

    def insert(self, key, value):
        """Insert a new node. Returns False if the key already exists."""
        new_node = BSTNode(key, value)

        if self.root is None:
            self.root = new_node
            self._size += 1
            return True

        current = self.root
        while True:
            if key < current.key:
                if current.left is None:
                    current.left = new_node
                    break
                current = current.left
            elif key > current.key:
                if current.right is None:
                    current.right = new_node
                    break
                current = current.right
            else:
                return False  # duplicate keys are not allowed

        self._size += 1
        return True

    def search(self, key):
        """Walk down from the root, going left or right at each node.
        Returns (value or None, path) where path lists every key compared."""
        path = []
        current = self.root
        while current is not None:
            path.append(current.key)
            if key == current.key:
                return current.value, path
            if key < current.key:
                current = current.left
            else:
                current = current.right
        return None, path

    def inorder(self):
        """Left subtree -> node -> right subtree. Yields values in ascending key order."""
        result = []
        self._inorder(self.root, result)
        return result

    def _inorder(self, node, result):
        if node is None:
            return
        self._inorder(node.left, result)
        result.append(node.value)
        self._inorder(node.right, result)

    def height(self):
        """Number of levels in the tree (0 for an empty tree)."""
        return self._height(self.root)

    def _height(self, node):
        if node is None:
            return 0
        return 1 + max(self._height(node.left), self._height(node.right))

    def __len__(self):
        return self._size

    def is_empty(self):
        return self.root is None

    def to_dict(self):
        """Nested representation of the real tree, sent to the browser
        so the DSA page can draw it node by node."""
        return self._node_to_dict(self.root)

    def _node_to_dict(self, node):
        if node is None:
            return None
        return {
            "key": node.key,
            "left": self._node_to_dict(node.left),
            "right": self._node_to_dict(node.right),
        }
