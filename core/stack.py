"""Stack: array-backed LIFO with doubling growth. C code: core/c/stack.c

| Method           | Time                |
| ---------------- | ------------------- |
| push             | O(1) amortised      |
| pop / peek       | O(1)                |
| is_empty / len   | O(1)                |
Space: O(n).
"""

from core._lib import STACK_EMPTY, fill, lib, on, plain, ref
from core.tracer import tracer_or_null


class StackEmpty(Exception):
    pass


lib.set_error_class(STACK_EMPTY, StackEmpty)


class Stack:
    _c = None

    def __init__(self, capacity=8, tracer=None, label=None):
        self._c = lib.stack_new(capacity)
        self.tracer = tracer_or_null(tracer)
        self._label = label
        self.label = label or (lambda v: v)

    def __del__(self, _free=lib.stack_free):
        _free(self._c)

    def push(self, item):
        """O(1) amortised."""
        lib.stack_push(self._c, item, ref(self._label), on(self.tracer))

    def pop(self):
        """O(1). Raises StackEmpty."""
        return lib.stack_pop(self._c, ref(self._label), on(self.tracer))

    def peek(self):
        """O(1). Raises StackEmpty."""
        return lib.stack_peek(self._c)

    def is_empty(self):
        return lib.stack_len(self._c) == 0

    def clear(self):
        lib.stack_clear(self._c)

    def to_list(self):
        """Bottom to top."""
        return fill(lib.stack_items, self._c)

    def __len__(self):
        return lib.stack_len(self._c)

    def snapshot(self):
        return {
            "type": "stack",
            "items": [plain(self.label(v)) for v in self.to_list()],
            "top": len(self) - 1,
            "capacity": lib.stack_capacity(self._c),
        }
