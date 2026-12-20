"""BitArray: a fixed-size array of bits packed into 64-bit words.

Used to record which route segments a berth is booked for: bit k set means
segment k (station k -> station k+1) is taken.

| Method                | Time      |
| --------------------- | --------- |
| get / set / clear     | O(1)      |
| set_range / clear_range / any_in / all_in | O(n/64) |
| count                 | O(n/64)   |
| first_set_before / first_set_from | O(n) worst case |
Space: O(n/64) words.
"""

from core.tracer import tracer_or_null

WORD = 64
FULL = (1 << WORD) - 1


def _mask(lo, hi):
    """Mask with bits lo..hi (inclusive) set, inside one word."""
    return ((1 << (hi - lo + 1)) - 1) << lo


class BitArray:
    def __init__(self, size, tracer=None):
        if size < 0:
            raise ValueError("size must be >= 0")
        self.size = size
        self._words = [0] * ((size + WORD - 1) // WORD or 1)
        self.tracer = tracer_or_null(tracer)

    def _check(self, i):
        if not 0 <= i < self.size:
            raise IndexError(f"bit {i} outside 0..{self.size - 1}")

    def _check_range(self, i, j):
        if i > j:
            raise ValueError(f"empty range {i}..{j}")
        self._check(i)
        self._check(j)

    # single bits --------------------------------------------------------
    def get(self, i):
        self._check(i)
        return (self._words[i // WORD] >> (i % WORD)) & 1 == 1

    def set(self, i):
        self.set_range(i, i)

    def clear(self, i):
        self.clear_range(i, i)

    # ranges -------------------------------------------------------------
    def _apply(self, i, j, fn):
        """Call fn(word_index, mask) for each word touched by bits i..j."""
        wi, wj = i // WORD, j // WORD
        for w in range(wi, wj + 1):
            lo = i % WORD if w == wi else 0
            hi = j % WORD if w == wj else WORD - 1
            r = fn(w, _mask(lo, hi))
            if r is not None:
                return r
        return None

    def set_range(self, i, j):
        """Set bits i..j inclusive. O(n/64)."""
        self._check_range(i, j)

        def f(w, m):
            self._words[w] |= m

        self._apply(i, j, f)
        self.tracer.step("set_range", lo=i, hi=j)

    def clear_range(self, i, j):
        """Clear bits i..j inclusive. O(n/64)."""
        self._check_range(i, j)

        def f(w, m):
            self._words[w] &= ~m & FULL

        self._apply(i, j, f)
        self.tracer.step("clear_range", lo=i, hi=j)

    def any_in(self, i, j):
        """True if any bit in i..j is set. O(n/64)."""
        self._check_range(i, j)
        hit = self._apply(i, j, lambda w, m: True if self._words[w] & m else None)
        self.tracer.step("any_in", lo=i, hi=j, result=bool(hit))
        return bool(hit)

    def all_in(self, i, j):
        """True if every bit in i..j is set. O(n/64)."""
        self._check_range(i, j)
        miss = self._apply(i, j, lambda w, m: True if self._words[w] & m != m else None)
        return not miss

    def count(self):
        """Number of set bits. O(n/64) words, popcount per word."""
        total = 0
        for w in self._words:
            while w:
                w &= w - 1  # Kernighan: clear lowest set bit
                total += 1
        return total

    def free_gap(self, i, j):
        """Length of the run of clear bits containing i..j (assumes i..j clear).

        Walks left from i-1 and right from j+1 until a set bit or the end.
        Used for best-fit berth choice. O(n).
        """
        lo = i
        while lo - 1 >= 0 and not self.get(lo - 1):
            lo -= 1
        hi = j
        while hi + 1 < self.size and not self.get(hi + 1):
            hi += 1
        return hi - lo + 1

    def copy(self):
        b = BitArray(self.size)
        for k in range(len(self._words)):
            b._words[k] = self._words[k]
        return b

    def to_string(self):
        return "".join("1" if self.get(k) else "0" for k in range(self.size))

    def snapshot(self):
        return {"type": "bits", "size": self.size, "bits": self.to_string()}

    def __len__(self):
        return self.size
