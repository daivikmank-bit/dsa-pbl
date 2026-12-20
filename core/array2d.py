"""SeatMatrix: a 2-D array (coaches x berths) stored in one flat row-major array.

Index of (coach, berth) = coach * berths_per_coach + berth.

| Method     | Time | Space |
| ---------- | ---- | ----- |
| get / set  | O(1) | O(1)  |
| row(coach) | O(b) | O(b)  |
| fill       | O(c*b) | O(1) |
Total space: O(c * b).
"""

from core.tracer import tracer_or_null


class SeatMatrix:
    def __init__(self, coaches, berths_per_coach, fill=None, coach_labels=None, tracer=None):
        if coaches <= 0 or berths_per_coach <= 0:
            raise ValueError("dimensions must be positive")
        self.coaches = coaches
        self.berths = berths_per_coach
        self._cells = [fill] * (coaches * berths_per_coach)
        self.coach_labels = coach_labels  # e.g. ["S1", "S2"], optional, for snapshots
        self.tracer = tracer_or_null(tracer)

    def _index(self, coach, berth):
        if not (0 <= coach < self.coaches) or not (0 <= berth < self.berths):
            raise IndexError(f"({coach}, {berth}) outside {self.coaches}x{self.berths}")
        return coach * self.berths + berth

    def get(self, coach, berth):
        """O(1)."""
        i = self._index(coach, berth)
        self.tracer.step("get", coach=coach, berth=berth, index=i)
        return self._cells[i]

    def set(self, coach, berth, value):
        """O(1)."""
        i = self._index(coach, berth)
        self.tracer.step("set", coach=coach, berth=berth, index=i)
        self._cells[i] = value

    def row(self, coach):
        """All berths of one coach. O(b)."""
        start = self._index(coach, 0)
        self.tracer.step("row", coach=coach, start=start, end=start + self.berths - 1)
        out = [None] * self.berths
        for b in range(self.berths):
            out[b] = self._cells[start + b]
        return out

    def fill(self, value):
        """O(c * b)."""
        for i in range(len(self._cells)):
            self._cells[i] = value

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
