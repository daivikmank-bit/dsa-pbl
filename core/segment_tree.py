"""SegmentTree with lazy propagation: range add, range max (seat occupancy).
C code: core/c/segment_tree.c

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
Space: O(n) (4n array slots). Values are whole numbers.
"""

from core._lib import lib, on, ref
from core.tracer import tracer_or_null


class SegmentTree:
    _c = None

    def __init__(self, n, values=None, tracer=None):
        if values is not None:
            values = list(values)
        self._c = lib.seg_new(n, ref(values))
        self.n = n
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.seg_free):
        _free(self._c)

    def range_add(self, l, r, v):
        """Add v to every position in l..r. O(log n)."""
        lib.seg_range_add(self._c, l, r, v, on(self.tracer))

    def query_max(self, l, r):
        """Max over l..r. O(log n)."""
        return lib.seg_query_max(self._c, l, r, on(self.tracer))

    def query_min(self, l, r):
        """Min over l..r. O(log n)."""
        return lib.seg_query_min(self._c, l, r, on(self.tracer))

    def point(self, i):
        return self.query_max(i, i)

    def to_list(self):
        return [self.query_max(i, i) for i in range(self.n)]

    def check_invariants(self):
        lib.seg_check(self._c)
        return True

    def snapshot(self, labels=None, max_depth=6):
        """Tree of {range, max, lazy}; labels name the segments (e.g. 'BPL-ET')."""

        def build(node, lo, hi, depth):
            d = {"id": node, "lo": lo, "hi": hi, "max": lib.seg_node_max(self._c, node),
                 "lazy": lib.seg_node_lazy(self._c, node),
                 "label": (labels[lo] if labels and lo == hi else f"[{lo},{hi}]"), "children": []}
            if lo != hi and depth < max_depth:
                mid = (lo + hi) // 2
                d["children"] = [build(2 * node, lo, mid, depth + 1),
                                 build(2 * node + 1, mid + 1, hi, depth + 1)]
            return d

        return {"type": "tree", "kind": "segment", "n": self.n, "leaves": self.to_list(),
                "root": build(1, 0, self.n - 1, 0)}
