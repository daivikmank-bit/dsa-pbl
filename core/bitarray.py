"""BitArray: a fixed-size array of bits packed into 64-bit words. C code: core/c/bitarray.c

Used to record which route segments a berth is booked for: bit k set means
segment k (station k -> station k+1) is taken.

| Method                | Time      |
| --------------------- | --------- |
| get / set / clear     | O(1)      |
| set_range / clear_range / any_in / all_in | O(k) for k bits |
| count                 | O(n)      |
| free_gap              | O(n) worst case |
Space: O(n/64) words.
"""

from core._lib import lib, on
from core.tracer import tracer_or_null


class BitArray:
    _c = None

    def __init__(self, size, tracer=None):
        self._c = lib.bits_new(size)
        self.size = size
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.bits_free):
        _free(self._c)

    # single bits --------------------------------------------------------
    def get(self, i):
        return lib.bits_get(self._c, i) == 1

    def set(self, i):
        self.set_range(i, i)

    def clear(self, i):
        self.clear_range(i, i)

    # ranges -------------------------------------------------------------
    def set_range(self, i, j):
        """Set bits i..j inclusive. O(k) for k bits."""
        lib.bits_set_range(self._c, i, j, on(self.tracer))

    def clear_range(self, i, j):
        """Clear bits i..j inclusive. O(k) for k bits."""
        lib.bits_clear_range(self._c, i, j, on(self.tracer))

    def any_in(self, i, j):
        """True if any bit in i..j is set. O(k) for k bits."""
        return lib.bits_any_in(self._c, i, j, on(self.tracer)) == 1

    def all_in(self, i, j):
        """True if every bit in i..j is set. O(k) for k bits."""
        return lib.bits_all_in(self._c, i, j) == 1

    def count(self):
        """Number of set bits. O(n)."""
        return lib.bits_count(self._c)

    def free_gap(self, i, j):
        """Length of the run of clear bits containing i..j (assumes i..j clear).

        Walks left from i-1 and right from j+1 until a set bit or the end.
        Used for best-fit berth choice. O(n).
        """
        return lib.bits_free_gap(self._c, i, j)

    def copy(self):
        b = BitArray.__new__(BitArray)
        b._c = lib.bits_copy(self._c)
        b.size = self.size
        b.tracer = tracer_or_null(None)
        return b

    def to_string(self):
        return lib.bits_string(self._c)

    def snapshot(self):
        return {"type": "bits", "size": self.size, "bits": self.to_string()}

    def __len__(self):
        return self.size
