"""SeatMatrix: a 2-D array (coaches x berths) stored in one flat row-major array.
C code: core/c/array2d.c

Index of (coach, berth) = coach * berths_per_coach + berth.

| Method     | Time | Space |
| ---------- | ---- | ----- |
| get / set  | O(1) | O(1)  |
| row(coach) | O(b) | O(b)  |
| fill       | O(c*b) | O(1) |
Total space: O(c * b).
"""

from core._lib import lib, on
from core.tracer import tracer_or_null


class SeatMatrix:
    _c = None

    def __init__(self, coaches, berths_per_coach, fill=None, coach_labels=None, tracer=None):
        self._c = lib.matrix_new(coaches, berths_per_coach, fill)
        self.coaches = coaches
        self.berths = berths_per_coach
        self.coach_labels = coach_labels  # e.g. ["S1", "S2"], optional, for snapshots
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.matrix_free):
        _free(self._c)

    def get(self, coach, berth):
        """O(1)."""
        return lib.matrix_get(self._c, coach, berth, on(self.tracer))

    def set(self, coach, berth, value):
        """O(1)."""
        lib.matrix_set(self._c, coach, berth, value, on(self.tracer))

    def row(self, coach):
        """All berths of one coach. O(b)."""
        out = []
        lib.matrix_row(self._c, coach, out, on(self.tracer))
        return out

    def fill(self, value):
        """O(c * b)."""
        lib.matrix_fill(self._c, value)

    def snapshot(self):
        rows = [self.row(c) for c in range(self.coaches)]
        return {
            "type": "grid",
            "rows": self.coaches,
            "cols": self.berths,
            "row_labels": self.coach_labels,
            "cells": [[_json_safe(v) for v in r] for r in rows],
        }


def _json_safe(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if hasattr(v, "snapshot"):
        return v.snapshot()
    return str(v)
