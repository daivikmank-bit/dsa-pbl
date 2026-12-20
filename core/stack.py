"""Stack: array-backed LIFO with doubling growth.

| Method           | Time                |
| ---------------- | ------------------- |
| push             | O(1) amortised      |
| pop / peek       | O(1)                |
| is_empty / len   | O(1)                |
Space: O(n).
"""

from core.tracer import tracer_or_null


class StackEmpty(Exception):
    pass


class Stack:
    def __init__(self, capacity=8, tracer=None, label=None):
        self._data = [None] * max(1, capacity)
        self._top = 0  # number of items; next free slot
        self.tracer = tracer_or_null(tracer)
        self.label = label or (lambda v: v)

    def _grow(self):
        bigger = [None] * (len(self._data) * 2)
        for i in range(self._top):
            bigger[i] = self._data[i]
        self._data = bigger
        self.tracer.step("grow", capacity=len(bigger))

    def push(self, item):
        """O(1) amortised."""
        if self._top == len(self._data):
            self._grow()
        self._data[self._top] = item
        self._top += 1
        self.tracer.step("push", index=self._top - 1, value=_s(self.label(item)))

    def pop(self):
        """O(1). Raises StackEmpty."""
        if self._top == 0:
            raise StackEmpty("pop from empty stack")
        self._top -= 1
        item = self._data[self._top]
        self._data[self._top] = None
        self.tracer.step("pop", index=self._top, value=_s(self.label(item)))
        return item

    def peek(self):
        """O(1). Raises StackEmpty."""
        if self._top == 0:
            raise StackEmpty("peek at empty stack")
        return self._data[self._top - 1]

    def is_empty(self):
        return self._top == 0

    def clear(self):
        self._data = [None] * len(self._data)
        self._top = 0

    def to_list(self):
        """Bottom to top."""
        return [self._data[i] for i in range(self._top)]

    def __len__(self):
        return self._top

    def snapshot(self):
        return {
            "type": "stack",
            "items": [_s(self.label(self._data[i])) for i in range(self._top)],
            "top": self._top - 1,
            "capacity": len(self._data),
        }


def _s(v):
    return v if isinstance(v, (int, float, str, bool)) or v is None else str(v)
