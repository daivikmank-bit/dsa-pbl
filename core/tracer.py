"""Tracer: records the steps a data structure takes so the DS Inspector can replay them.

Every mutating (and most querying) method in ``core/`` calls ``tracer.step(...)``
with a small JSON-safe dict such as ``{"op": "rotate_left", "node": 12}`` and
``tracer.count("comparisons")`` for the operation card in the UI
("AVL insert: O(log n), 4 comparisons, 1 rotation").

A structure built without a tracer uses ``NULL_TRACER``, which ignores
everything, so benchmarks are not slowed down by tracing.

Complexity: step() and count() are O(1); drain() is O(s) for s recorded steps.
"""


class Tracer:
    """Collects steps and counters for the current operation."""

    def __init__(self, enabled=True, max_steps=5000):
        self.enabled = enabled
        self.max_steps = max_steps
        self.steps = []
        self.counters = {}  # small, fixed set of counter names: output only
        self.truncated = False

    def step(self, op, **data):
        """Record one step. O(1)."""
        if not self.enabled:
            return
        if len(self.steps) >= self.max_steps:
            self.truncated = True
            return
        data["op"] = op
        self.steps.append(data)

    def count(self, name, n=1):
        """Add ``n`` to a named counter (comparisons, rotations, swaps...). O(1)."""
        if not self.enabled:
            return
        self.counters[name] = self.counters.get(name, 0) + n

    def clear(self):
        self.steps = []
        self.counters = {}
        self.truncated = False

    def drain(self):
        """Return everything recorded since the last drain and reset. O(s)."""
        out = {
            "steps": self.steps,
            "counters": self.counters,
            "truncated": self.truncated,
        }
        self.clear()
        return out


class _NullTracer(Tracer):
    def __init__(self):
        super().__init__(enabled=False)

    def step(self, op, **data):
        pass

    def count(self, name, n=1):
        pass


NULL_TRACER = _NullTracer()


def tracer_or_null(tracer):
    return tracer if tracer is not None else NULL_TRACER
