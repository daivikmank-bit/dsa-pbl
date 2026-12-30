"""BST: binary search tree, the ordered index behind RailFix.
C code: core/c/bst.c, traversals in core/c/binary_node.c

Used for the train-number index, bookings by (journey date, PNR), station-name
search (prefix = a key range), departures by time and platform occupancy.

Inserting sorted keys makes it a linked list of height n. ``build_balanced``
avoids that for data that arrives sorted: it inserts the middle key first, then
the middles of each half (a level-order walk over index ranges, using the
lab queue), giving height floor(log2 n). Written iteratively (explicit stack)
so a skewed tree of 100k keys cannot overflow the call stack.

| Method                               | Average      | Worst (skewed) |
| ------------------------------------ | ------------ | -------------- |
| insert / search / delete             | O(log n)     | O(n)           |
| min / max / floor / ceiling          | O(log n)     | O(n)           |
| range(lo, hi) / prefix(p)            | O(log n + k) | O(n)           |
| inorder / preorder / postorder / levelorder | O(n)  | O(n)           |
| build_balanced (sorted input)        | O(n log n)   | O(n log n)     |
| height                               | O(n)         | O(n)           |
Space: O(n).
"""

from core._lib import fill, lib, on
from core.tracer import tracer_or_null


class BST:
    _c = None

    def __init__(self, tracer=None):
        self._c = lib.bst_new()
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.bst_free):
        _free(self._c)

    def insert(self, key, value=None):
        """Insert or overwrite. O(h)."""
        lib.bst_insert(self._c, key, value, on(self.tracer))

    def search(self, key, default=None):
        """O(h)."""
        return lib.bst_search(self._c, key, default, on(self.tracer))

    def contains(self, key):
        return lib.bst_contains(self._c, key, on(self.tracer)) == 1

    __contains__ = contains

    def delete(self, key):
        """Remove key; raises KeyError if missing. O(h)."""
        return lib.bst_delete(self._c, key, on(self.tracer))

    @classmethod
    def build_balanced(cls, pairs, tracer=None):
        """BST of height floor(log2 n) from (key, value) pairs already in key order."""
        t = cls(tracer=tracer)
        lib.bst_build_balanced(t._c, [k for k, _ in pairs], [v for _, v in pairs], on(t.tracer))
        return t

    # ordered access --------------------------------------------------------------
    def range(self, lo, hi):
        """(key, value) pairs with lo <= key <= hi, in order. Skips subtrees outside. O(h + k)."""
        out = []
        lib.bst_range(self._c, lo, hi, out, on(self.tracer))
        return out

    range_query = range

    def prefix(self, text, k=None):
        """Keys (strings) starting with text, in order: the range [text, text + max char]."""
        rows = self.range(text, text + "\U0010ffff")
        return rows if k is None else rows[:k]

    def min(self):
        return lib.bst_edge(self._c, 0)

    def max(self):
        return lib.bst_edge(self._c, 1)

    def floor(self, key):
        """Largest (key, value) with key <= given key, or None. O(h)."""
        return lib.bst_nearest(self._c, key, 0, on(self.tracer))

    def ceiling(self, key):
        """Smallest (key, value) with key >= given key, or None. O(h)."""
        return lib.bst_nearest(self._c, key, 1, on(self.tracer))

    # traversals ------------------------------------------------------------------
    def inorder(self):
        """Left, root, right. O(n)."""
        return fill(lib.bst_walk, self._c, 0)

    items = inorder

    def preorder(self):
        """Root, left, right. O(n)."""
        return fill(lib.bst_walk, self._c, 1)

    def postorder(self):
        """Left, right, root. O(n)."""
        return fill(lib.bst_walk, self._c, 2)

    def levelorder(self):
        """Breadth first, using the lab queue. O(n)."""
        return fill(lib.bst_walk, self._c, 3)

    def keys(self):
        return [k for k, _ in self.inorder()]

    def values(self):
        return [v for _, v in self.inorder()]

    def height(self):
        """Edges on the longest root-to-leaf path; -1 for empty. O(n)."""
        return lib.bin_height(lib.bst_root(self._c))

    def __len__(self):
        return lib.bst_len(self._c)

    def check_invariants(self):
        ks = self.keys()
        for i in range(1, len(ks)):
            if not ks[i - 1] < ks[i]:
                raise AssertionError("BST order broken")
        if len(ks) != len(self):
            raise AssertionError("size mismatch")
        return True

    def snapshot(self, max_nodes=255):
        return {"type": "tree", "kind": "bst", "height": self.height(), "size": len(self),
                "root": binary_snapshot(lib.bst_root(self._c), max_nodes)}


def binary_snapshot(root, max_nodes=255):
    """Nested dicts {id, label, children:[left, right]} for a C binary tree, at most max_nodes nodes."""
    made = [None]                        # made[id] -> its dict; a parent's row always comes first
    for node_id, label, parent, side in fill(lib.bin_rows, root, max_nodes):
        d = {"id": node_id, "label": label, "children": [None, None]}
        made.append(d)
        if parent:
            made[parent]["children"][side] = d
    return made[1] if len(made) > 1 else None
