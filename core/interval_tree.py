"""IntervalTree: an AVL tree of half-open intervals [lo, hi), augmented with max_hi.

Platform allocation: each interval is a train's stay at a platform, from
arrival to departure in minutes. Half-open means a train leaving at 10:15 and
one arriving at 10:15 do not clash.

Nodes are ordered by (lo, hi, seq); every node also stores the largest hi in
its subtree, so whole subtrees that end before the query starts are skipped.

| Method                 | Time           |
| ---------------------- | -------------- |
| insert(lo, hi, item)   | O(log n)       |
| delete(handle)         | O(log n)       |
| overlaps(lo, hi)       | O(log n + k)   |  all k intervals that overlap
| any_overlap(lo, hi)    | O(log n)       |
Space: O(n).
"""

from core.tracer import tracer_or_null


class _Node:
    __slots__ = ("key", "lo", "hi", "item", "left", "right", "height", "max_hi")

    def __init__(self, key, lo, hi, item):
        self.key = key  # (lo, hi, seq): unique, also the delete handle
        self.lo = lo
        self.hi = hi
        self.item = item
        self.left = None
        self.right = None
        self.height = 1
        self.max_hi = hi


def _h(n):
    return n.height if n else 0


def _m(n):
    return n.max_hi if n else float("-inf")


def _fix(n):
    n.height = 1 + max(_h(n.left), _h(n.right))
    n.max_hi = max(n.hi, _m(n.left), _m(n.right))


class IntervalTree:
    def __init__(self, tracer=None):
        self.root = None
        self._size = 0
        self._seq = 0
        self.tracer = tracer_or_null(tracer)

    # balancing -----------------------------------------------------------
    def _rot_right(self, y):
        x = y.left
        y.left, x.right = x.right, y
        _fix(y)
        _fix(x)
        self.tracer.count("rotations")
        self.tracer.step("rotate_right", node=list(y.key[:2]))
        return x

    def _rot_left(self, x):
        y = x.right
        x.right, y.left = y.left, x
        _fix(x)
        _fix(y)
        self.tracer.count("rotations")
        self.tracer.step("rotate_left", node=list(x.key[:2]))
        return y

    def _balance(self, n):
        _fix(n)
        b = _h(n.left) - _h(n.right)
        if b > 1:
            if _h(n.left.left) < _h(n.left.right):
                n.left = self._rot_left(n.left)
            return self._rot_right(n)
        if b < -1:
            if _h(n.right.right) < _h(n.right.left):
                n.right = self._rot_right(n.right)
            return self._rot_left(n)
        return n

    # insert / delete -----------------------------------------------------
    def insert(self, lo, hi, item=None):
        """Add [lo, hi). Returns a handle for delete(). O(log n)."""
        if not lo < hi:
            raise ValueError("interval must have lo < hi")
        self._seq += 1
        key = (lo, hi, self._seq)
        self.root = self._insert(self.root, _Node(key, lo, hi, item))
        self._size += 1
        self.tracer.step("insert", lo=lo, hi=hi)
        return key

    def _insert(self, n, new):
        if n is None:
            return new
        self.tracer.count("comparisons")
        if new.key < n.key:
            n.left = self._insert(n.left, new)
        else:
            n.right = self._insert(n.right, new)
        return self._balance(n)

    def delete(self, handle):
        """Remove the interval returned by insert(). O(log n)."""
        self._removed = None
        self.root = self._delete(self.root, handle)
        if self._removed is None:
            raise KeyError(handle)
        self._size -= 1
        self.tracer.step("delete", lo=handle[0], hi=handle[1])
        return self._removed

    def _delete(self, n, key):
        if n is None:
            return None
        if key < n.key:
            n.left = self._delete(n.left, key)
        elif n.key < key:
            n.right = self._delete(n.right, key)
        else:
            self._removed = (n.lo, n.hi, n.item)
            if n.left is None:
                return n.right
            if n.right is None:
                return n.left
            s = n.right
            while s.left is not None:
                s = s.left
            saved = self._removed
            n.right = self._delete(n.right, s.key)
            self._removed = saved
            n.key, n.lo, n.hi, n.item = s.key, s.lo, s.hi, s.item
        return self._balance(n)

    # queries -------------------------------------------------------------
    def overlaps(self, lo, hi):
        """Every (lo, hi, item) overlapping [lo, hi), ordered by start. O(log n + k)."""
        out = []
        self._collect(self.root, lo, hi, out)
        self.tracer.step("overlaps", lo=lo, hi=hi, found=len(out))
        return out

    def _collect(self, n, lo, hi, out):
        if n is None:
            return
        self.tracer.count("visits")
        if n.max_hi <= lo:  # everything here ends before the query starts
            self.tracer.count("pruned")
            return
        self._collect(n.left, lo, hi, out)
        if n.lo < hi and lo < n.hi:
            out.append((n.lo, n.hi, n.item))
        if n.lo < hi:  # right subtree starts at >= n.lo
            self._collect(n.right, lo, hi, out)

    def any_overlap(self, lo, hi):
        """One overlapping interval or None. O(log n)."""
        n = self.root
        while n is not None:
            self.tracer.count("visits")
            if n.lo < hi and lo < n.hi:
                return n.lo, n.hi, n.item
            if n.left is not None and n.left.max_hi > lo:
                n = n.left
            else:
                n = n.right
        return None

    def items(self):
        out = []
        self._inorder(self.root, out)
        return out

    def _inorder(self, n, out):
        if n:
            self._inorder(n.left, out)
            out.append((n.lo, n.hi, n.item))
            self._inorder(n.right, out)

    def __len__(self):
        return self._size

    def check_invariants(self):
        self._check(self.root)
        return True

    def _check(self, n):
        if n is None:
            return 0, float("-inf")
        hl, ml = self._check(n.left)
        hr, mr = self._check(n.right)
        if n.left and not n.left.key < n.key or n.right and not n.key < n.right.key:
            raise AssertionError("order broken")
        if abs(hl - hr) > 1 or n.height != 1 + max(hl, hr):
            raise AssertionError("unbalanced or stale height")
        if n.max_hi != max(n.hi, ml, mr):
            raise AssertionError("stale max_hi")
        return n.height, n.max_hi

    def snapshot(self):
        def build(n):
            if n is None:
                return None
            return {"id": n.key[2], "label": f"[{n.lo},{n.hi})", "max_hi": n.max_hi,
                    "item": None if n.item is None else str(n.item),
                    "children": [build(n.left), build(n.right)]}

        return {"type": "tree", "kind": "interval", "size": self._size, "root": build(self.root)}
