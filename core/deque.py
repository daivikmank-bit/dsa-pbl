"""Deque: double-ended queue on a growable ring buffer.

Used by the sliding-window rate limiter: each client keeps a deque of its
request timestamps; old ones are popped from the front, new ones pushed at the
back, and a request is allowed only if the window holds fewer than the limit.

| Method                         | Time            |
| ------------------------------ | --------------- |
| push_back / push_front         | O(1) amortised  |
| pop_front / pop_back           | O(1)            |
| peek_front / peek_back         | O(1)            |
Space: O(n).
"""

from core.tracer import tracer_or_null


class DequeEmpty(Exception):
    pass


class Deque:
    def __init__(self, capacity=8, tracer=None):
        self._data = [None] * max(1, capacity)
        self._head = 0
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    def _cap(self):
        return len(self._data)

    def _grow(self):
        old, cap = self._data, self._cap()
        self._data = [None] * (cap * 2)
        for k in range(self._size):
            self._data[k] = old[(self._head + k) % cap]
        self._head = 0
        self.tracer.step("grow", capacity=len(self._data))

    def push_back(self, item):
        if self._size == self._cap():
            self._grow()
        slot = (self._head + self._size) % self._cap()
        self._data[slot] = item
        self._size += 1
        self.tracer.step("push_back", slot=slot, value=str(item))

    def push_front(self, item):
        if self._size == self._cap():
            self._grow()
        self._head = (self._head - 1) % self._cap()
        self._data[self._head] = item
        self._size += 1
        self.tracer.step("push_front", slot=self._head, value=str(item))

    def pop_front(self):
        if self._size == 0:
            raise DequeEmpty("pop_front from empty deque")
        item = self._data[self._head]
        self._data[self._head] = None
        slot = self._head
        self._head = (self._head + 1) % self._cap()
        self._size -= 1
        self.tracer.step("pop_front", slot=slot, value=str(item))
        return item

    def pop_back(self):
        if self._size == 0:
            raise DequeEmpty("pop_back from empty deque")
        slot = (self._head + self._size - 1) % self._cap()
        item = self._data[slot]
        self._data[slot] = None
        self._size -= 1
        self.tracer.step("pop_back", slot=slot, value=str(item))
        return item

    def peek_front(self):
        if self._size == 0:
            raise DequeEmpty("peek_front on empty deque")
        return self._data[self._head]

    def peek_back(self):
        if self._size == 0:
            raise DequeEmpty("peek_back on empty deque")
        return self._data[(self._head + self._size - 1) % self._cap()]

    def is_empty(self):
        return self._size == 0

    def to_list(self):
        return [self._data[(self._head + k) % self._cap()] for k in range(self._size)]

    def __len__(self):
        return self._size

    def snapshot(self):
        return {"type": "deque", "items": [str(v) for v in self.to_list()]}


class SlidingWindowLimiter:
    """Allow at most ``limit`` requests per ``window`` time units per client.

    allow(t) is O(1) amortised: each timestamp is pushed once and popped once.
    The engine keeps one limiter per client in a HashTable.
    """

    def __init__(self, limit, window, tracer=None):
        self.limit = limit
        self.window = window
        self.times = Deque(capacity=limit + 1, tracer=tracer)

    def allow(self, t):
        while not self.times.is_empty() and self.times.peek_front() <= t - self.window:
            self.times.pop_front()
        if len(self.times) < self.limit:
            self.times.push_back(t)
            return True
        return False
