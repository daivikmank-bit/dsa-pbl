"""SegmentTree with lazy propagation: range add, range max (seat occupancy).

For one (train, date, class), leaf k counts how many berths are booked on
route segment k (station k -> k+1). A journey from station i to j uses
segments i..j-1, so:

* booking:      range_add(i, j - 1, +1)
* cancelling:   range_add(i, j - 1, -1)
* sold out?:    query_max(i, j - 1) >= capacity

Every node stores the max of its range *including* its own pending add, and
``lazy[node]`` is an add not yet pushed to its children. So
``mx[node] == max(mx[left], mx[right]) + lazy[node]`` always holds.

| Method                | Time      |
| --------------------- | --------- |
| build                 | O(n)      |
| range_add(l, r, v)    | O(log n)  |
| query_max(l, r)       | O(log n)  |
| query_min(l, r)       | O(log n)  |
| point(i)              | O(log n)  |
Space: O(n) (4n array slots).
"""

from core.tracer import tracer_or_null

NEG_INF = float("-inf")
POS_INF = float("inf")


class SegmentTree:
    def __init__(self, n, values=None, tracer=None):
        if n <= 0:
            raise ValueError("n must be positive")
        self.n = n
        self.mx = [0] * (4 * n)
        self.mn = [0] * (4 * n)
        self.lazy = [0] * (4 * n)
        self.tracer = tracer_or_null(tracer)
        if values is not None:
            if len(values) != n:
                raise ValueError("values must have length n")
            self._build(1, 0, n - 1, values)

    def _build(self, node, lo, hi, values):
        if lo == hi:
            self.mx[node] = self.mn[node] = values[lo]
            return
        mid = (lo + hi) // 2
        self._build(2 * node, lo, mid, values)
        self._build(2 * node + 1, mid + 1, hi, values)
        self._pull(node)

    def _pull(self, node):
        l, r = 2 * node, 2 * node + 1
        self.mx[node] = (self.mx[l] if self.mx[l] > self.mx[r] else self.mx[r]) + self.lazy[node]
        self.mn[node] = (self.mn[l] if self.mn[l] < self.mn[r] else self.mn[r]) + self.lazy[node]

    def _check_range(self, l, r):
        if not (0 <= l <= r < self.n):
            raise IndexError(f"range {l}..{r} outside 0..{self.n - 1}")

    # update --------------------------------------------------------------
    def range_add(self, l, r, v):
        """Add v to every position in l..r. O(log n)."""
        self._check_range(l, r)
        self.tracer.step("range_add", lo=l, hi=r, value=v)
        self._add(1, 0, self.n - 1, l, r, v)

    def _add(self, node, lo, hi, l, r, v):
        self.tracer.count("nodes_visited")
        if l <= lo and hi <= r:
            self.mx[node] += v
            self.mn[node] += v
            self.lazy[node] += v
            self.tracer.step("tag", node=node, lo=lo, hi=hi, lazy=self.lazy[node])
            return
        mid = (lo + hi) // 2
        if l <= mid:
            self._add(2 * node, lo, mid, l, r, v)
        if r > mid:
            self._add(2 * node + 1, mid + 1, hi, l, r, v)
        self._pull(node)
        self.tracer.step("pull", node=node, lo=lo, hi=hi, max=self.mx[node])

    # queries -------------------------------------------------------------
    def query_max(self, l, r):
        """Max over l..r. O(log n)."""
        self._check_range(l, r)
        res = self._query(1, 0, self.n - 1, l, r, True)
        self.tracer.step("query_max", lo=l, hi=r, result=res)
        return res

    def query_min(self, l, r):
        """Min over l..r. O(log n)."""
        self._check_range(l, r)
        return self._query(1, 0, self.n - 1, l, r, False)

    def _query(self, node, lo, hi, l, r, want_max):
        """Lazy tags on the path are added on the way back up (no push-down)."""
        self.tracer.count("nodes_visited")
        if l <= lo and hi <= r:
            self.tracer.step("cover", node=node, lo=lo, hi=hi)
            return self.mx[node] if want_max else self.mn[node]
        mid = (lo + hi) // 2
        best = NEG_INF if want_max else POS_INF
        if l <= mid:
            a = self._query(2 * node, lo, mid, l, r, want_max)
            best = a
        if r > mid:
            b = self._query(2 * node + 1, mid + 1, hi, l, r, want_max)
            best = (b if b > best else best) if want_max else (b if b < best else best)
        return best + self.lazy[node]

    def point(self, i):
        return self.query_max(i, i)

    def to_list(self):
        return [self.query_max(i, i) for i in range(self.n)]

    def check_invariants(self):
        self._check(1, 0, self.n - 1)
        return True

    def _check(self, node, lo, hi):
        if lo == hi:
            if self.mx[node] != self.mn[node]:
                raise AssertionError(f"leaf {node}: max != min")
            return
        mid = (lo + hi) // 2
        self._check(2 * node, lo, mid)
        self._check(2 * node + 1, mid + 1, hi)
        l, r = 2 * node, 2 * node + 1
        if self.mx[node] != max(self.mx[l], self.mx[r]) + self.lazy[node]:
            raise AssertionError(f"node {node} [{lo},{hi}] max is stale")
        if self.mn[node] != min(self.mn[l], self.mn[r]) + self.lazy[node]:
            raise AssertionError(f"node {node} [{lo},{hi}] min is stale")

    def snapshot(self, labels=None, max_depth=6):
        """Tree of {range, max, lazy}; labels name the segments (e.g. 'BPL-ET')."""

        def build(node, lo, hi, depth):
            d = {"id": node, "lo": lo, "hi": hi, "max": self.mx[node], "lazy": self.lazy[node],
                 "label": (labels[lo] if labels and lo == hi else f"[{lo},{hi}]"), "children": []}
            if lo != hi and depth < max_depth:
                mid = (lo + hi) // 2
                d["children"] = [build(2 * node, lo, mid, depth + 1),
                                 build(2 * node + 1, mid + 1, hi, depth + 1)]
            return d

        return {"type": "tree", "kind": "segment", "n": self.n, "leaves": self.to_list(),
                "root": build(1, 0, self.n - 1, 0)}
