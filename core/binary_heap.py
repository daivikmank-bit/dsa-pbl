"""Binary heaps: MinHeap and MaxHeap sharing one array-based base class.
C code: core/c/binary_heap.c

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

from core._lib import HEAP_EMPTY, fill, lib, on, ref
from core.tracer import tracer_or_null


class HeapEmpty(Exception):
    pass


lib.set_error_class(HEAP_EMPTY, HeapEmpty)


class _BinaryHeap:
    kind = "heap"
    _c = None

    def __init__(self, key=None, tracer=None, label=None):
        self._key, self._label = key, label    # the C heap borrows key, so it must stay alive here
        self.key = key or (lambda x: x)
        self.label = label or (lambda x: x)
        self._c = lib.heap_new(self.kind == "max", ref(key))
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.heap_free):
        _free(self._c)

    def push(self, item):
        """O(log n)."""
        return lib.heap_push(self._c, item, ref(self._label), on(self.tracer))

    def pop(self):
        """Remove and return the top item. O(log n)."""
        return lib.heap_pop(self._c, ref(self._label), on(self.tracer))

    def peek(self):
        """O(1)."""
        return lib.heap_peek(self._c)

    def pushpop(self, item):
        """Push then pop, in one sift. O(log n)."""
        return lib.heap_pushpop(self._c, item, on(self.tracer))

    def decrease_key(self, i, item):
        """Replace the item at index i with one at least as near the top. O(log n).

        For a MinHeap this lowers the key; for a MaxHeap it raises it.
        """
        return lib.heap_decrease_key(self._c, i, item, ref(self._label), on(self.tracer))

    def remove_at(self, i):
        """Remove the item at index i. O(log n)."""
        return lib.heap_remove_at(self._c, i, ref(self._label), on(self.tracer))

    def index_where(self, pred):
        """Index of the first item matching pred, or -1. O(n)."""
        return lib.heap_index_where(self._c, pred)

    def heapify(self, items):
        """Replace contents with ``items`` and build the heap bottom-up. O(n)."""
        lib.heap_heapify(self._c, list(items), on(self.tracer))

    @classmethod
    def from_items(cls, items, key=None, tracer=None):
        h = cls(key=key, tracer=tracer)
        h.heapify(items)
        return h

    def is_empty(self):
        return lib.heap_len(self._c) == 0

    def __len__(self):
        return lib.heap_len(self._c)

    def items(self):
        """Array order (not sorted). O(n)."""
        return fill(lib.heap_items, self._c)

    def check_invariants(self):
        lib.heap_check(self._c)
        return True

    def snapshot(self):
        items = self.items()
        return {
            "type": "heap",
            "kind": self.kind,
            "array": [_s(self.label(x)) for x in items],
            "keys": [_s(self.key(x)) for x in items],
        }


class MinHeap(_BinaryHeap):
    kind = "min"


class MaxHeap(_BinaryHeap):
    kind = "max"


def _s(v):
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, tuple):
        return [_s(x) for x in v]
    return str(v)


def heap_sort(items, key=None, reverse=False, tracer=None):
    """Return a new list sorted by key: heapify, then pop every item. O(n log n).

    Stable: each item remembers its input position, so equal keys come out
    in the order they went in (also when reverse=True).
    """
    out = []
    lib.heap_sort(list(items), ref(key), bool(reverse), out, on(tracer_or_null(tracer)))
    return out
