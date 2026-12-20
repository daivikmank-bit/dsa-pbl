"""CircularQueue: fixed-capacity FIFO ring buffer (the Tatkal waiting room).

head points at the oldest item; tail = (head + size) % capacity is the next
free slot. When full, enqueue refuses (the user is told to try again).

| Method              | Time |
| ------------------- | ---- |
| enqueue / dequeue   | O(1) |
| peek / is_full      | O(1) |
| position_of(token)  | O(n) |
| front(k)            | O(k) |
| pointers()          | O(1) |
Space: O(capacity).
"""

from core.tracer import tracer_or_null


class QueueFull(Exception):
    pass


class QueueEmpty(Exception):
    pass


class CircularQueue:
    def __init__(self, capacity, tracer=None):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._data = [None] * capacity
        self._head = 0
        self._size = 0
        self.tracer = tracer_or_null(tracer)

    def is_full(self):
        return self._size == self.capacity

    def is_empty(self):
        return self._size == 0

    def enqueue(self, item):
        """O(1). Raises QueueFull."""
        if self.is_full():
            self.tracer.step("reject_full", value=str(item))
            raise QueueFull("waiting room is full")
        tail = (self._head + self._size) % self.capacity
        self._data[tail] = item
        self._size += 1
        self.tracer.step("enqueue", slot=tail, value=str(item))
        return tail

    def try_enqueue(self, item):
        """Like enqueue, but returns False instead of raising when full."""
        try:
            self.enqueue(item)
            return True
        except QueueFull:
            return False

    def dequeue(self):
        """O(1). Raises QueueEmpty."""
        if self._size == 0:
            raise QueueEmpty("dequeue from empty queue")
        slot = self._head
        item = self._data[slot]
        self._data[slot] = None
        self._head = (self._head + 1) % self.capacity
        self._size -= 1
        self.tracer.step("dequeue", slot=slot, value=str(item))
        return item

    def peek(self):
        if self._size == 0:
            raise QueueEmpty("peek at empty queue")
        return self._data[self._head]

    def position_of(self, item):
        """0-based place in line, or -1. O(n)."""
        for k in range(self._size):
            if self._data[(self._head + k) % self.capacity] == item:
                return k
        return -1

    def front(self, k):
        """The first k items from head (oldest first), without removing them. O(k)."""
        n = k if k < self._size else self._size
        return [self._data[(self._head + m) % self.capacity] for m in range(n)]

    def pointers(self):
        """(head, tail, size): where the ring starts, where the next item goes, how full it is. O(1)."""
        return self._head, (self._head + self._size) % self.capacity, self._size

    def to_list(self):
        return [self._data[(self._head + k) % self.capacity] for k in range(self._size)]

    def __len__(self):
        return self._size

    def snapshot(self):
        return {
            "type": "ring",
            "capacity": self.capacity,
            "slots": [None if v is None else str(v) for v in self._data],
            "head": self._head,
            "tail": (self._head + self._size) % self.capacity,
            "size": self._size,
        }
