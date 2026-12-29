"""Queue using a circular linked list (the waitlist, RAC, Tatkal waiting room, BFS).

Only a ``tail`` pointer is kept: the list is circular, so ``tail.next`` is the
head. Enqueue links a node after the tail and moves the tail; dequeue unlinks
``tail.next``. An optional capacity makes it a bounded waiting room.

| Method                        | Time |
| ----------------------------- | ---- |
| enqueue / dequeue / peek      | O(1) |
| is_full / is_empty / len      | O(1) |
| remove(key) / position_of     | O(n) |
| front(k)                      | O(k) |
Space: O(n).

SlidingWindowLimiter (Tatkal rate limiting) keeps one such queue of request
timestamps per client: old timestamps leave at the head, new ones join at the
tail, so allow() is O(1) amortised.
"""

from core.tracer import tracer_or_null


class QueueEmpty(Exception):
    pass


class QueueFull(Exception):
    pass


class _Node:
    __slots__ = ("value", "next")

    def __init__(self, value):
        self.value = value
        self.next = None


class CircularLinkedQueue:
    def __init__(self, capacity=None, key=None, tracer=None):
        if capacity is not None and capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self.key = key or (lambda v: v)   # key(value) -> identifier for remove / position_of
        self._tail = None
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    # core operations -------------------------------------------------------------
    def enqueue(self, value):
        """Link a node after the tail; it becomes the new tail. O(1). Raises QueueFull."""
        if self.is_full():
            self.tracer.step("reject_full", value=str(self.key(value)))
            raise QueueFull("queue is full")
        n = _Node(value)
        if self._tail is None:
            n.next = n                     # one node: points at itself
        else:
            n.next = self._tail.next       # new node -> head
            self._tail.next = n            # old tail -> new node
        self._tail = n
        self._size += 1
        self.tracer.step("enqueue", value=str(self.key(value)), position=self._size - 1)
        return self._size - 1

    def try_enqueue(self, value):
        """Like enqueue, but returns False instead of raising when full."""
        if self.is_full():
            self.tracer.step("reject_full", value=str(self.key(value)))
            return False
        self.enqueue(value)
        return True

    def dequeue(self):
        """Unlink the head (tail.next). O(1). Raises QueueEmpty."""
        if self._tail is None:
            raise QueueEmpty("dequeue from empty queue")
        head = self._tail.next
        if head is self._tail:
            self._tail = None
        else:
            self._tail.next = head.next
        self._size -= 1
        self.tracer.step("dequeue", value=str(self.key(head.value)))
        return head.value

    def peek(self):
        if self._tail is None:
            raise QueueEmpty("peek at empty queue")
        return self._tail.next.value

    def peek_back(self):
        if self._tail is None:
            raise QueueEmpty("peek at empty queue")
        return self._tail.value

    # searching and removal in the middle ------------------------------------------
    def remove_first_where(self, pred):
        """Unlink and return the first value with pred(value) true, or None. O(n)."""
        if self._tail is None:
            return None
        prev, cur = self._tail, self._tail.next
        for _ in range(self._size):
            self.tracer.count("visits")
            if pred(cur.value):
                if cur is prev:            # the only node
                    self._tail = None
                else:
                    prev.next = cur.next
                    if cur is self._tail:
                        self._tail = prev
                self._size -= 1
                self.tracer.step("remove", value=str(self.key(cur.value)))
                return cur.value
            prev, cur = cur, cur.next
        return None

    def remove(self, key_value):
        """Remove the first item with this key (e.g. a cancelled passenger). O(n)."""
        return self.remove_first_where(lambda v: self.key(v) == key_value)

    def position_of(self, key_value):
        """0-based place in line, or -1. O(n)."""
        for i, v in enumerate(self):
            if self.key(v) == key_value:
                return i
        return -1

    def front(self, k):
        """The first k values, oldest first, without removing them. O(k)."""
        out = []
        for v in self:
            if len(out) >= k:
                break
            out.append(v)
        return out

    # state ---------------------------------------------------------------------
    def is_empty(self):
        return self._size == 0

    def is_full(self):
        return self.capacity is not None and self._size >= self.capacity

    def __len__(self):
        return self._size

    def __iter__(self):
        if self._tail is None:
            return
        cur = self._tail.next
        for _ in range(self._size):
            yield cur.value
            cur = cur.next

    def to_list(self):
        return list(iter(self))

    def snapshot(self, max_nodes=40):
        values = self.front(max_nodes)
        return {
            "type": "list",
            "circular": True,
            "doubly": False,
            "nodes": [{"id": i, "label": str(self.key(v))} for i, v in enumerate(values)],
            "head": 0 if self._size else None,
            "tail": len(values) - 1 if self._size and len(values) == self._size else None,
            "size": self._size,
            "capacity": self.capacity,
        }


class SlidingWindowLimiter:
    """Allow at most ``limit`` requests per ``window`` time units for one client.

    Timestamps wait in a circular-linked-list queue: each is enqueued once and
    dequeued once, so allow(t) is O(1) amortised.
    """

    def __init__(self, limit, window, tracer=None):
        self.limit = limit
        self.window = window
        self.times = CircularLinkedQueue(capacity=limit, tracer=tracer)

    def allow(self, t):
        while not self.times.is_empty() and self.times.peek() <= t - self.window:
            self.times.dequeue()
        return self.times.try_enqueue(t)
