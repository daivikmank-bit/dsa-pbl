"""IndexedPriorityQueue: a min-heap of (item, priority) that knows where each item is.

A HashTable maps item -> array index, so update(item, priority) finds the
item in O(1) and re-sifts it in O(log n). Dijkstra uses this for decrease-key.
Ties are broken by insertion order so results are deterministic.

| Method                  | Time            |
| ----------------------- | --------------- |
| push(item, priority)    | O(log n)        |
| pop()                   | O(log n)        |
| update(item, priority)  | O(log n)        |
| contains / priority_of  | O(1) average    |
Space: O(n).
"""

from core.hash_table import HashTable
from core.tracer import tracer_or_null


class PQEmpty(Exception):
    pass


class IndexedPriorityQueue:
    def __init__(self, tracer=None):
        self._items = [None] * 8
        self._prio = [None] * 8
        self._order = [0] * 8  # insertion counter, tie-breaker
        self._n = 0
        self._counter = 0
        self._pos = HashTable()
        self.tracer = tracer_or_null(tracer)

    def _less(self, i, j):
        self.tracer.count("comparisons")
        a, b = self._prio[i], self._prio[j]
        if a != b:
            return a < b
        return self._order[i] < self._order[j]

    def _swap(self, i, j):
        self._items[i], self._items[j] = self._items[j], self._items[i]
        self._prio[i], self._prio[j] = self._prio[j], self._prio[i]
        self._order[i], self._order[j] = self._order[j], self._order[i]
        self._pos.put(self._items[i], i)
        self._pos.put(self._items[j], j)
        self.tracer.count("swaps")

    def _up(self, i):
        while i > 0:
            p = (i - 1) // 2
            if self._less(i, p):
                self._swap(i, p)
                i = p
            else:
                break

    def _down(self, i):
        while True:
            l, r, m = 2 * i + 1, 2 * i + 2, i
            if l < self._n and self._less(l, m):
                m = l
            if r < self._n and self._less(r, m):
                m = r
            if m == i:
                return
            self._swap(i, m)
            i = m

    def _grow(self):
        cap = len(self._items) * 2
        for name in ("_items", "_prio", "_order"):
            old = getattr(self, name)
            new = [None] * cap
            for k in range(self._n):
                new[k] = old[k]
            setattr(self, name, new)

    def push(self, item, priority):
        if item in self._pos:
            raise ValueError(f"{item!r} already queued; use update()")
        if self._n == len(self._items):
            self._grow()
        i = self._n
        self._items[i], self._prio[i], self._order[i] = item, priority, self._counter
        self._counter += 1
        self._pos.put(item, i)
        self._n += 1
        self.tracer.step("push", item=str(item), priority=priority)
        self._up(i)

    def pop(self):
        """Return (item, priority) with the smallest priority."""
        if self._n == 0:
            raise PQEmpty("pop from empty queue")
        item, prio = self._items[0], self._prio[0]
        self._n -= 1
        if self._n:
            self._items[0] = self._items[self._n]
            self._prio[0] = self._prio[self._n]
            self._order[0] = self._order[self._n]
            self._pos.put(self._items[0], 0)
        self._items[self._n] = self._prio[self._n] = None
        self._pos.delete(item)
        if self._n:
            self._down(0)
        self.tracer.step("pop", item=str(item), priority=prio)
        return item, prio

    def peek(self):
        if self._n == 0:
            raise PQEmpty("peek at empty queue")
        return self._items[0], self._prio[0]

    def update(self, item, priority):
        """Change an item's priority (either direction). O(log n)."""
        i = self._pos.get(item)
        if i is None:
            raise KeyError(item)
        old = self._prio[i]
        self._prio[i] = priority
        self.tracer.step("update", item=str(item), old=old, new=priority)
        if priority < old:
            self._up(i)
        else:
            self._down(i)

    def push_or_update(self, item, priority):
        if item in self._pos:
            self.update(item, priority)
        else:
            self.push(item, priority)

    def contains(self, item):
        return item in self._pos

    __contains__ = contains

    def priority_of(self, item):
        i = self._pos.get(item)
        if i is None:
            raise KeyError(item)
        return self._prio[i]

    def is_empty(self):
        return self._n == 0

    def __len__(self):
        return self._n

    def check_invariants(self):
        for i in range(1, self._n):
            if self._less(i, (i - 1) // 2):
                raise AssertionError(f"heap property broken at {i}")
        for i in range(self._n):
            if self._pos.get(self._items[i]) != i:
                raise AssertionError(f"position map wrong for {self._items[i]!r}")
        if len(self._pos) != self._n:
            raise AssertionError("position map size mismatch")
        return True

    def snapshot(self):
        return {
            "type": "heap",
            "kind": "min",
            "array": [str(self._items[k]) for k in range(self._n)],
            "keys": [self._prio[k] for k in range(self._n)],
        }
