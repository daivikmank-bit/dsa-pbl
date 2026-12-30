"""Queue using a circular linked list (the waitlist, RAC, Tatkal waiting room, BFS).
C code: core/c/queue.c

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

from core._lib import QUEUE_EMPTY, QUEUE_FULL, fill, lib, on, ref
from core.tracer import tracer_or_null


class QueueEmpty(Exception):
    pass


class QueueFull(Exception):
    pass


lib.set_error_class(QUEUE_EMPTY, QueueEmpty)
lib.set_error_class(QUEUE_FULL, QueueFull)


class _Node:
    """A look at one C node, to show the links. Only valid until the queue changes."""

    def __init__(self, c):
        self._c = c
        self.value = lib.qnode_value(c)

    @property
    def next(self):
        c = lib.qnode_next(self._c)
        return self if c == self._c else _Node(c)


class CircularLinkedQueue:
    _c = None
    _owner = None            # set when the C queue belongs to another structure
    _seen_tail = None

    def __init__(self, capacity=None, key=None, tracer=None):
        if capacity is not None and capacity <= 0:
            raise ValueError("capacity must be positive")
        self._c = lib.queue_new(capacity or 0, ref(key))
        self._wrap(capacity, key, tracer)

    def _wrap(self, capacity, key, tracer=None):
        self.capacity = capacity
        self._key = key                   # the C queue borrows it, so it must stay alive here
        self.key = key or (lambda v: v)   # key(value) -> identifier for remove / position_of
        self.tracer = tracer_or_null(tracer)

    @classmethod
    def _borrow(cls, c, capacity, key, owner):
        """Wrap a queue that lives inside ``owner``, which stays responsible for freeing it."""
        q = cls.__new__(cls)
        q._c, q._owner = c, owner
        q._wrap(capacity, key)
        return q

    def __del__(self, _free=lib.queue_free):
        if self._owner is None:
            _free(self._c)

    @property
    def _tail(self):
        c = lib.queue_tail(self._c)
        if c is None:
            self._seen_tail = None
        elif self._seen_tail is None or self._seen_tail._c != c:
            self._seen_tail = _Node(c)
        return self._seen_tail

    # core operations -------------------------------------------------------------
    def enqueue(self, value):
        """Link a node after the tail; it becomes the new tail. O(1). Raises QueueFull."""
        return lib.queue_enqueue(self._c, value, on(self.tracer))

    def try_enqueue(self, value):
        """Like enqueue, but returns False instead of raising when full."""
        return bool(lib.queue_try_enqueue(self._c, value, on(self.tracer)))

    def dequeue(self):
        """Unlink the head (tail.next). O(1). Raises QueueEmpty."""
        return lib.queue_dequeue(self._c, on(self.tracer))

    def peek(self):
        return lib.queue_peek(self._c, 0)

    def peek_back(self):
        return lib.queue_peek(self._c, 1)

    # searching and removal in the middle ------------------------------------------
    def remove_first_where(self, pred):
        """Unlink and return the first value with pred(value) true, or None. O(n)."""
        return lib.queue_remove(self._c, None, id(pred), on(self.tracer))

    def remove(self, key_value):
        """Remove the first item with this key (e.g. a cancelled passenger). O(n)."""
        return lib.queue_remove(self._c, id(key_value), None, on(self.tracer))

    def position_of(self, key_value):
        """0-based place in line, or -1. O(n)."""
        return lib.queue_position(self._c, key_value)

    def front(self, k):
        """The first k values, oldest first, without removing them. O(k)."""
        return fill(lib.queue_front, self._c, k)

    # state ---------------------------------------------------------------------
    def is_empty(self):
        return lib.queue_len(self._c) == 0

    def is_full(self):
        return bool(lib.queue_is_full(self._c))

    def __len__(self):
        return lib.queue_len(self._c)

    def __iter__(self):
        return iter(self.to_list())

    def to_list(self):
        return self.front(len(self))

    def snapshot(self, max_nodes=40):
        values, size = self.front(max_nodes), len(self)
        return {
            "type": "list",
            "circular": True,
            "doubly": False,
            "nodes": [{"id": i, "label": str(self.key(v))} for i, v in enumerate(values)],
            "head": 0 if size else None,
            "tail": len(values) - 1 if size and len(values) == size else None,
            "size": size,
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
        q = self.times
        return bool(lib.limiter_allow(q._c, t - self.window, t, on(q.tracer)))
