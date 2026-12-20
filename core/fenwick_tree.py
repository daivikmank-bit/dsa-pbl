"""FenwickTree (binary indexed tree): prefix sums with point updates.

Admin reports: one tree for bookings per day and one for revenue per day.
Index i (0-based outside) is stored at i + 1 inside; node k covers the
range (k - lowbit(k), k] where lowbit(k) = k & -k.

| Method               | Time      |
| -------------------- | --------- |
| update(i, delta)     | O(log n)  |
| prefix_sum(i)        | O(log n)  |  sum of 0..i
| range_sum(l, r)      | O(log n)  |
| value(i)             | O(log n)  |
| build(values)        | O(n)      |
Space: O(n).
"""

from core.tracer import tracer_or_null


class FenwickTree:
    def __init__(self, n, values=None, tracer=None):
        if n <= 0:
            raise ValueError("n must be positive")
        self.n = n
        self.tree = [0] * (n + 1)
        self.tracer = tracer_or_null(tracer)
        if values is not None:
            self.build(values)

    def build(self, values):
        """O(n): add each node's total into its parent once."""
        if len(values) != self.n:
            raise ValueError("values must have length n")
        t = [0] * (self.n + 1)
        for i in range(self.n):
            t[i + 1] = values[i]
        for k in range(1, self.n + 1):
            p = k + (k & -k)
            if p <= self.n:
                t[p] += t[k]
        self.tree = t

    def _check(self, i):
        if not 0 <= i < self.n:
            raise IndexError(f"index {i} outside 0..{self.n - 1}")

    def update(self, i, delta):
        """Add delta at position i. O(log n)."""
        self._check(i)
        k = i + 1
        touched = []
        while k <= self.n:
            self.tree[k] += delta
            touched.append(k)
            self.tracer.count("nodes")
            k += k & -k
        self.tracer.step("update", index=i, delta=delta, nodes=touched)

    def prefix_sum(self, i):
        """Sum of positions 0..i (0 if i < 0). O(log n)."""
        if i < 0:
            return 0
        self._check(i)
        k, total, touched = i + 1, 0, []
        while k > 0:
            total += self.tree[k]
            touched.append(k)
            self.tracer.count("nodes")
            k -= k & -k
        self.tracer.step("prefix_sum", index=i, nodes=touched, result=total)
        return total

    def range_sum(self, l, r):
        """Sum of positions l..r. O(log n)."""
        if l > r:
            raise ValueError("l must be <= r")
        self._check(l)
        self._check(r)
        return self.prefix_sum(r) - self.prefix_sum(l - 1)

    def value(self, i):
        return self.range_sum(i, i)

    def to_list(self):
        return [self.value(i) for i in range(self.n)]

    def snapshot(self, labels=None):
        cells = []
        for k in range(1, self.n + 1):
            lo = k - (k & -k)
            cells.append({"index": k - 1, "covers": [lo, k - 1], "sum": self.tree[k],
                          "label": labels[k - 1] if labels else str(k - 1)})
        return {"type": "fenwick", "n": self.n, "cells": cells}
