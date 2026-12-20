"""RouteList: a doubly linked list of a train's stops, in order.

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

from core.tracer import tracer_or_null


class Node:
    __slots__ = ("value", "prev", "next", "id")

    def __init__(self, value, node_id):
        self.value = value
        self.prev = None
        self.next = None
        self.id = node_id


class RouteList:
    def __init__(self, key=None, tracer=None):
        # key(value) -> identifier used by find/slice (e.g. station code)
        self.key = key or (lambda v: v)
        self.head = None
        self.tail = None
        self._size = 0
        self._next_id = 0
        self.tracer = tracer_or_null(tracer)

    def _new_node(self, value):
        n = Node(value, self._next_id)
        self._next_id += 1
        return n

    def append_stop(self, value):
        """Add at the end. O(1)."""
        n = self._new_node(value)
        if self.tail is None:
            self.head = self.tail = n
        else:
            n.prev = self.tail
            self.tail.next = n
            self.tail = n
        self._size += 1
        self.tracer.step("append", node=n.id, value=str(self.key(value)))
        return n

    def insert_after(self, node, value):
        """Insert after ``node``. O(1)."""
        if node is None:
            raise ValueError("node is None")
        if node is self.tail:
            return self.append_stop(value)
        n = self._new_node(value)
        n.prev, n.next = node, node.next
        node.next.prev = n
        node.next = n
        self._size += 1
        self.tracer.step("insert_after", after=node.id, node=n.id, value=str(self.key(value)))
        return n

    def remove(self, node):
        """Unlink ``node``. O(1)."""
        if node.prev:
            node.prev.next = node.next
        else:
            self.head = node.next
        if node.next:
            node.next.prev = node.prev
        else:
            self.tail = node.prev
        node.prev = node.next = None
        self._size -= 1
        self.tracer.step("remove", node=node.id)
        return node.value

    def find(self, key_value):
        """First node whose key equals key_value. O(n)."""
        cur, steps = self.head, 0
        while cur is not None:
            steps += 1
            self.tracer.count("visits")
            if self.key(cur.value) == key_value:
                self.tracer.step("find", node=cur.id, found=True, visits=steps)
                return cur
            cur = cur.next
        self.tracer.step("find", found=False, visits=steps)
        return None

    def index_of(self, key_value):
        """Position of key_value, or -1. O(n)."""
        i, cur = 0, self.head
        while cur is not None:
            if self.key(cur.value) == key_value:
                return i
            cur, i = cur.next, i + 1
        return -1

    def slice(self, from_key, to_key):
        """Stops from from_key to to_key inclusive, if from_key comes first.

        Returns a Python list of values, or None if either key is missing or
        the order is wrong. O(n).
        """
        start = self.find(from_key)
        if start is None:
            return None
        out = []
        cur = start
        while cur is not None:
            out.append(cur.value)
            if self.key(cur.value) == to_key:
                self.tracer.step("slice", start=start.id, end=cur.id, length=len(out))
                return out
            cur = cur.next
        return None

    def to_list(self):
        out, cur = [], self.head
        while cur is not None:
            out.append(cur.value)
            cur = cur.next
        return out

    def reversed_list(self):
        out, cur = [], self.tail
        while cur is not None:
            out.append(cur.value)
            cur = cur.prev
        return out

    def __iter__(self):
        cur = self.head
        while cur is not None:
            yield cur.value
            cur = cur.next

    def __len__(self):
        return self._size

    def snapshot(self):
        nodes, cur = [], self.head
        while cur is not None:
            nodes.append({"id": cur.id, "label": str(self.key(cur.value))})
            cur = cur.next
        return {"type": "list", "doubly": True, "nodes": nodes}
