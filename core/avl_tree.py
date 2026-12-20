"""AVLTree: self-balancing BST (the train-number index).

Each node stores its height; after every insert or delete the path back to
the root is rebalanced with single or double rotations so that the heights of
any node's two subtrees differ by at most 1. Height stays <= 1.44 log2(n+2).

| Method                     | Time          |
| -------------------------- | ------------- |
| insert / delete / search   | O(log n)      |
| range(lo, hi)              | O(log n + k)  |
| min / max / floor / ceiling| O(log n)      |
| inorder                    | O(n)          |
Space: O(n); recursion depth O(log n).
"""

from core.bst import binary_snapshot
from core.tracer import tracer_or_null


class _Node:
    __slots__ = ("key", "value", "left", "right", "height")

    def __init__(self, key, value):
        self.key = key
        self.value = value
        self.left = None
        self.right = None
        self.height = 1  # a leaf has height 1; empty subtree 0


def _h(n):
    return n.height if n is not None else 0


def _fix(n):
    n.height = 1 + (_h(n.left) if _h(n.left) > _h(n.right) else _h(n.right))


def _balance(n):
    return _h(n.left) - _h(n.right)


class AVLTree:
    def __init__(self, tracer=None):
        self.root = None
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    # rotations ----------------------------------------------------------
    def _rotate_right(self, y):
        x = y.left
        y.left = x.right
        x.right = y
        _fix(y)
        _fix(x)
        self.tracer.count("rotations")
        self.tracer.step("rotate_right", node=_s(y.key), new_root=_s(x.key))
        return x

    def _rotate_left(self, x):
        y = x.right
        x.right = y.left
        y.left = x
        _fix(x)
        _fix(y)
        self.tracer.count("rotations")
        self.tracer.step("rotate_left", node=_s(x.key), new_root=_s(y.key))
        return y

    def _rebalance(self, n):
        _fix(n)
        b = _balance(n)
        if b > 1:
            if _balance(n.left) < 0:  # left-right case
                n.left = self._rotate_left(n.left)
            return self._rotate_right(n)
        if b < -1:
            if _balance(n.right) > 0:  # right-left case
                n.right = self._rotate_right(n.right)
            return self._rotate_left(n)
        return n

    # insert -------------------------------------------------------------
    def insert(self, key, value=None):
        """Insert or overwrite. O(log n)."""
        self._added = False
        self.root = self._insert(self.root, key, value)
        if self._added:
            self._size += 1
        self.tracer.step("insert", key=_s(key))

    def _insert(self, n, key, value):
        if n is None:
            self._added = True
            return _Node(key, value)
        self.tracer.count("comparisons")
        self.tracer.step("visit", key=_s(n.key))
        if key == n.key:
            n.value = value
            return n
        if key < n.key:
            n.left = self._insert(n.left, key, value)
        else:
            n.right = self._insert(n.right, key, value)
        return self._rebalance(n)

    # delete -------------------------------------------------------------
    def delete(self, key):
        """Remove key and return its value; raises KeyError. O(log n)."""
        self._removed = _MISSING
        self.root = self._delete(self.root, key)
        if self._removed is _MISSING:
            raise KeyError(key)
        self._size -= 1
        self.tracer.step("delete", key=_s(key))
        return self._removed

    def _delete(self, n, key):
        if n is None:
            return None
        self.tracer.count("comparisons")
        if key < n.key:
            n.left = self._delete(n.left, key)
        elif key > n.key:
            n.right = self._delete(n.right, key)
        else:
            self._removed = n.value
            if n.left is None:
                return n.right
            if n.right is None:
                return n.left
            s = n.right
            while s.left is not None:
                s = s.left
            n.key, n.value = s.key, s.value
            saved = self._removed
            n.right = self._delete(n.right, s.key)
            self._removed = saved
        return self._rebalance(n)

    # queries ------------------------------------------------------------
    def _find(self, key):
        n = self.root
        while n is not None:
            self.tracer.count("comparisons")
            self.tracer.step("visit", key=_s(n.key))
            if key == n.key:
                return n
            n = n.left if key < n.key else n.right
        return None

    def search(self, key, default=None):
        """O(log n)."""
        n = self._find(key)
        return default if n is None else n.value

    def contains(self, key):
        return self._find(key) is not None

    __contains__ = contains

    def range(self, lo, hi):
        """All (key, value) with lo <= key <= hi, in order. O(log n + k)."""
        out = []
        self._range(self.root, lo, hi, out)
        return out

    def _range(self, n, lo, hi, out):
        if n is None:
            return
        self.tracer.count("visits")
        if lo < n.key:
            self._range(n.left, lo, hi, out)
        if lo <= n.key <= hi:
            out.append((n.key, n.value))
        if n.key < hi:
            self._range(n.right, lo, hi, out)

    def min(self):
        n = self.root
        if n is None:
            return None
        while n.left is not None:
            n = n.left
        return n.key, n.value

    def max(self):
        n = self.root
        if n is None:
            return None
        while n.right is not None:
            n = n.right
        return n.key, n.value

    def floor(self, key):
        """Largest (key, value) with key' <= key, or None. O(log n)."""
        n, best = self.root, None
        while n is not None:
            if n.key == key:
                return n.key, n.value
            if n.key < key:
                best, n = (n.key, n.value), n.right
            else:
                n = n.left
        return best

    def ceiling(self, key):
        """Smallest (key, value) with key' >= key, or None. O(log n)."""
        n, best = self.root, None
        while n is not None:
            if n.key == key:
                return n.key, n.value
            if n.key > key:
                best, n = (n.key, n.value), n.left
            else:
                n = n.right
        return best

    def inorder(self):
        out = []
        self._inorder(self.root, out)
        return out

    def _inorder(self, n, out):
        if n is None:
            return
        self._inorder(n.left, out)
        out.append((n.key, n.value))
        self._inorder(n.right, out)

    def keys(self):
        return [k for k, _ in self.inorder()]

    def values(self):
        return [v for _, v in self.inorder()]

    def height(self):
        """Edges on the longest path (-1 for empty), to match BST.height()."""
        return _h(self.root) - 1

    def __len__(self):
        return self._size

    def check_invariants(self):
        count = self._check(self.root, None, None)
        if count != self._size:
            raise AssertionError(f"size {self._size} but {count} nodes")
        return True

    def _check(self, n, lo, hi):
        if n is None:
            return 0
        if (lo is not None and not lo < n.key) or (hi is not None and not n.key < hi):
            raise AssertionError(f"order broken at {n.key!r}")
        left = self._check(n.left, lo, n.key)
        right = self._check(n.right, n.key, hi)
        expect = 1 + max(_h(n.left), _h(n.right))
        if n.height != expect:
            raise AssertionError(f"stale height at {n.key!r}")
        if abs(_balance(n)) > 1:
            raise AssertionError(f"unbalanced at {n.key!r}")
        return 1 + left + right

    def snapshot(self, max_nodes=255):
        return {
            "type": "tree",
            "kind": "avl",
            "height": self.height(),
            "size": self._size,
            "root": binary_snapshot(self.root, max_nodes,
                                    extra=lambda n: {"balance": _balance(n), "h": n.height}),
        }


_MISSING = object()


def _s(v):
    return v if isinstance(v, (int, float, str, bool)) or v is None else str(v)
