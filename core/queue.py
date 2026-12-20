"""LinkedQueue: singly linked FIFO with head and tail pointers (the waitlist).

| Method             | Time |
| ------------------ | ---- |
| enqueue / dequeue  | O(1) |
| peek               | O(1) |
| remove(key)        | O(n) |
| position_of(key)   | O(n) |
Space: O(n).
"""

from core.tracer import tracer_or_null


class QueueEmpty(Exception):
    pass


class _Node:
    __slots__ = ("value", "next")

    def __init__(self, value):
        self.value = value
        self.next = None


class LinkedQueue:
    def __init__(self, key=None, tracer=None):
        # key(value) -> identifier for remove/position_of (e.g. PNR)
        self.key = key or (lambda v: v)
        self._head = None
        self._tail = None
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    def enqueue(self, value):
        """O(1)."""
        n = _Node(value)
        if self._tail is None:
            self._head = self._tail = n
        else:
            self._tail.next = n
            self._tail = n
        self._size += 1
        self.tracer.step("enqueue", value=str(self.key(value)), position=self._size - 1)

    def dequeue(self):
        """O(1). Raises QueueEmpty."""
        if self._head is None:
            raise QueueEmpty("dequeue from empty queue")
        n = self._head
        self._head = n.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        self.tracer.step("dequeue", value=str(self.key(n.value)))
        return n.value

    def peek(self):
        if self._head is None:
            raise QueueEmpty("peek at empty queue")
        return self._head.value

    def remove(self, key_value):
        """Remove the first item with this key (e.g. a cancelled PNR). O(n).

        Returns the removed value, or None.
        """
        prev, cur = None, self._head
        while cur is not None:
            self.tracer.count("visits")
            if self.key(cur.value) == key_value:
                self._unlink(prev, cur)
                self.tracer.step("remove", value=str(key_value))
                return cur.value
            prev, cur = cur, cur.next
        return None

    def remove_first_where(self, pred):
        """Remove and return the first value for which pred(value) is true. O(n)."""
        prev, cur = None, self._head
        while cur is not None:
            self.tracer.count("visits")
            if pred(cur.value):
                self._unlink(prev, cur)
                self.tracer.step("remove", value=str(self.key(cur.value)))
                return cur.value
            prev, cur = cur, cur.next
        return None

    def _unlink(self, prev, cur):
        if prev is None:
            self._head = cur.next
        else:
            prev.next = cur.next
        if cur is self._tail:
            self._tail = prev
        self._size -= 1

    def position_of(self, key_value):
        i, cur = 0, self._head
        while cur is not None:
            if self.key(cur.value) == key_value:
                return i
            cur, i = cur.next, i + 1
        return -1

    def is_empty(self):
        return self._size == 0

    def __iter__(self):
        cur = self._head
        while cur is not None:
            yield cur.value
            cur = cur.next

    def to_list(self):
        return list(iter(self))

    def __len__(self):
        return self._size

    def snapshot(self):
        return {
            "type": "list",
            "doubly": False,
            "nodes": [{"id": i, "label": str(self.key(v))} for i, v in enumerate(self)],
            "head": 0 if self._size else None,
            "tail": self._size - 1 if self._size else None,
        }
