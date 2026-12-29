"""Binary heaps: MinHeap and MaxHeap sharing one array-based base class.

The heap is a complete binary tree stored in an array:
parent(i) = (i - 1) // 2, children 2i + 1 and 2i + 2.
A ``key`` function maps items to priorities, so the same heap orders berths,
quota waitlist entries, held berths by expiry or simulation events.
``heap_sort`` (heapify, then pop n times) is RailFix's only sort.

| Method                  | Time      |
| ----------------------- | --------- |
| push                    | O(log n)  |
| pop                     | O(log n)  |
| peek                    | O(1)      |
| decrease_key(i, item)   | O(log n)  |  (moves item i toward the top)
| remove_at(i)            | O(log n)  |
| heapify(items)          | O(n)      |  (bottom-up, Floyd's method)
| heap_sort(items, key)   | O(n log n)|  stable: ties keep their input order
Space: O(n).
"""

from core.tracer import tracer_or_null


class HeapEmpty(Exception):
    pass


class _BinaryHeap:
    kind = "heap"

    def __init__(self, key=None, tracer=None, label=None):
        self.key = key or (lambda x: x)
        self.label = label or (lambda x: x)
        self._a = [None] * 8
        self._n = 0
        self.tracer = tracer_or_null(tracer)

    # subclasses define which of two keys belongs nearer the top
    def _before(self, ka, kb):
        raise NotImplementedError

    def _higher(self, i, j):
        """True if item i must sit above item j."""
        self.tracer.count("comparisons")
        return self._before(self.key(self._a[i]), self.key(self._a[j]))

    def _swap(self, i, j):
        self._a[i], self._a[j] = self._a[j], self._a[i]
        self.tracer.count("swaps")
        self.tracer.step("swap", i=i, j=j)

    def _sift_up(self, i):
        while i > 0:
            p = (i - 1) // 2
            if self._higher(i, p):
                self._swap(i, p)
                i = p
            else:
                break
        return i

    def _sift_down(self, i):
        n = self._n
        while True:
            l, r, best = 2 * i + 1, 2 * i + 2, i
            if l < n and self._higher(l, best):
                best = l
            if r < n and self._higher(r, best):
                best = r
            if best == i:
                return i
            self._swap(i, best)
            i = best

    def _grow(self):
        bigger = [None] * (len(self._a) * 2)
        for k in range(self._n):
            bigger[k] = self._a[k]
        self._a = bigger

    # public API ---------------------------------------------------------
    def push(self, item):
        """O(log n)."""
        if self._n == len(self._a):
            self._grow()
        self._a[self._n] = item
        self._n += 1
        self.tracer.step("push", index=self._n - 1, value=_s(self.label(item)))
        return self._sift_up(self._n - 1)

    def pop(self):
        """Remove and return the top item. O(log n)."""
        if self._n == 0:
            raise HeapEmpty("pop from empty heap")
        top = self._a[0]
        self._n -= 1
        self._a[0] = self._a[self._n]
        self._a[self._n] = None
        self.tracer.step("pop", value=_s(self.label(top)))
        if self._n:
            self._sift_down(0)
        return top

    def peek(self):
        """O(1)."""
        if self._n == 0:
            raise HeapEmpty("peek at empty heap")
        return self._a[0]

    def pushpop(self, item):
        """Push then pop, in one sift. O(log n)."""
        if self._n and self._before(self.key(self._a[0]), self.key(item)):
            top, self._a[0] = self._a[0], item
            self._sift_down(0)
            return top
        return item

    def decrease_key(self, i, item):
        """Replace the item at index i with one at least as near the top. O(log n).

        For a MinHeap this lowers the key; for a MaxHeap it raises it.
        """
        if not 0 <= i < self._n:
            raise IndexError(i)
        if self._before(self.key(self._a[i]), self.key(item)):
            raise ValueError("new key would move the item away from the top")
        self._a[i] = item
        self.tracer.step("decrease_key", index=i, value=_s(self.label(item)))
        return self._sift_up(i)

    def remove_at(self, i):
        """Remove the item at index i. O(log n)."""
        if not 0 <= i < self._n:
            raise IndexError(i)
        item = self._a[i]
        self._n -= 1
        if i != self._n:
            self._a[i] = self._a[self._n]
            self._a[self._n] = None
            j = self._sift_up(i)
            if j == i:
                self._sift_down(i)
        else:
            self._a[i] = None
        self.tracer.step("remove_at", index=i, value=_s(self.label(item)))
        return item

    def index_where(self, pred):
        """Index of the first item matching pred, or -1. O(n)."""
        for k in range(self._n):
            if pred(self._a[k]):
                return k
        return -1

    def heapify(self, items):
        """Replace contents with ``items`` and build the heap bottom-up. O(n)."""
        n = len(items)
        self._a = [None] * max(8, n)
        for k in range(n):
            self._a[k] = items[k]
        self._n = n
        for i in range(n // 2 - 1, -1, -1):
            self._sift_down(i)
        self.tracer.step("heapify", size=n)

    @classmethod
    def from_items(cls, items, key=None, tracer=None):
        h = cls(key=key, tracer=tracer)
        h.heapify(items)
        return h

    def is_empty(self):
        return self._n == 0

    def __len__(self):
        return self._n

    def items(self):
        """Array order (not sorted). O(n)."""
        return [self._a[k] for k in range(self._n)]

    def check_invariants(self):
        for i in range(1, self._n):
            p = (i - 1) // 2
            if self._before(self.key(self._a[i]), self.key(self._a[p])):
                raise AssertionError(f"heap property broken at {i} (parent {p})")
        return True

    def snapshot(self):
        return {
            "type": "heap",
            "kind": self.kind,
            "array": [_s(self.label(self._a[k])) for k in range(self._n)],
            "keys": [_s(self.key(self._a[k])) for k in range(self._n)],
        }


class MinHeap(_BinaryHeap):
    kind = "min"

    def _before(self, ka, kb):
        return ka < kb


class MaxHeap(_BinaryHeap):
    kind = "max"

    def _before(self, ka, kb):
        return ka > kb


def _s(v):
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, tuple):
        return [_s(x) for x in v]
    return str(v)


def heap_sort(items, key=None, reverse=False, tracer=None):
    """Return a new list sorted by key: heapify, then pop every item. O(n log n).

    Stable: each item is paired with its input position, so equal keys come out
    in the order they went in (also when reverse=True).
    """
    key = key or (lambda x: x)
    if reverse:
        h = MaxHeap(key=lambda e: (e[0], -e[1]), tracer=tracer)
    else:
        h = MinHeap(key=lambda e: (e[0], e[1]), tracer=tracer)
    h.heapify([(key(x), i, x) for i, x in enumerate(items)])
    out = []
    while not h.is_empty():
        out.append(h.pop()[2])
    return out
