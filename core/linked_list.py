"""RouteList: a doubly linked list of a train's stops, in order. C code: core/c/linked_list.c

Each node holds a stop (any object; the engine stores a dict with station
code, arrival, departure and km).

| Method                 | Time |
| ---------------------- | ---- |
| append_stop            | O(1) |
| insert_after(node, x)  | O(1) |
| remove(node)           | O(1) |
| find(pred) / index_of  | O(n) |
| slice(from, to)        | O(n) |
Space: O(n).
"""

from core._lib import fill, lib, on, ref
from core.tracer import tracer_or_null


class Node:
    """Handle on one C node; it keeps its list alive."""

    __slots__ = ("_c", "_list")

    def __init__(self, c, owner):
        self._c = c
        self._list = owner

    value = property(lambda self: lib.rnode_value(self._c))
    id = property(lambda self: lib.rnode_id(self._c))
    next = property(lambda self: self._list._node(lib.rnode_next(self._c)))
    prev = property(lambda self: self._list._node(lib.rnode_prev(self._c)))

    def __eq__(self, other):
        return isinstance(other, Node) and self._c == other._c

    def __hash__(self):
        return hash(self._c)


class RouteList:
    _c = None

    def __init__(self, key=None, tracer=None):
        # key(value) -> identifier used by find/slice (e.g. station code)
        self._key = key                  # the C list borrows it, so it must stay alive here
        self.key = key or (lambda v: v)
        self._c = lib.route_new(ref(key))
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.route_free):
        _free(self._c)

    def _node(self, c):
        return None if c is None else Node(c, self)

    def _own(self, node):
        if node is None:
            raise ValueError("node is None")
        if node._list is not self:
            raise ValueError("node belongs to another list")
        return node._c

    head = property(lambda self: self._node(lib.route_head(self._c)))
    tail = property(lambda self: self._node(lib.route_tail(self._c)))

    def append_stop(self, value):
        """Add at the end. O(1)."""
        return self._node(lib.route_append(self._c, value, on(self.tracer)))

    def insert_after(self, node, value):
        """Insert after ``node``. O(1)."""
        return self._node(lib.route_insert_after(self._c, self._own(node), value, on(self.tracer)))

    def remove(self, node):
        """Unlink ``node``. O(1)."""
        return lib.route_remove(self._c, self._own(node), on(self.tracer))

    def find(self, key_value):
        """First node whose key equals key_value. O(n)."""
        return self._node(lib.route_find(self._c, key_value, on(self.tracer)))

    def index_of(self, key_value):
        """Position of key_value, or -1. O(n)."""
        return lib.route_index_of(self._c, key_value)

    def slice(self, from_key, to_key):
        """Stops from from_key to to_key inclusive, if from_key comes first.

        Returns a Python list of values, or None if either key is missing or
        the order is wrong. O(n).
        """
        out = []
        return out if lib.route_slice(self._c, from_key, to_key, out, on(self.tracer)) else None

    def to_list(self):
        return fill(lib.route_values, self._c, 0)

    def reversed_list(self):
        return fill(lib.route_values, self._c, 1)

    def __iter__(self):
        return iter(self.to_list())

    def __len__(self):
        return lib.route_len(self._c)

    def snapshot(self):
        return {"type": "list", "doubly": True, "nodes": fill(lib.route_labels, self._c)}
