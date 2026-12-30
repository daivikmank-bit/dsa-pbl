"""HashTable: open addressing with double hashing (default) or linear probing.
C code: core/c/hash_table.c

Every key lives in one slot of a power-of-two array. A key's probe sequence is

    linear:  i_k = (h1 + k) mod m
    double:  i_k = (h1 + k * h2) mod m,   h2 = second hash forced odd

An odd step is coprime with a power-of-two m, so double hashing visits every
slot. Deleting leaves a tombstone, so later keys on the same probe sequence
are still found; tombstones are dropped when the table is rebuilt. The table
doubles when (keys + tombstones) / m passes 0.6.

The hash functions are written in C (FNV-1a for strings, a 64-bit mixer for
ints, combined for tuples) so the demo can show exactly where a PNR lands.

| Method              | Average | Worst |
| ------------------- | ------- | ----- |
| put / get / delete  | O(1)    | O(n)  |
| resize (amortised)  | O(1)    | O(n)  |
| items / keys        | O(m) for m slots |
Space: O(m), m < 2 / 0.6 * n after a resize.
"""

from core._lib import fill, lib, on
from core.tracer import tracer_or_null

PROBING = ("double", "linear")
_MISSING = object()

rf_hash = lib.hash_key      # RailFix hash for str, int, bool, None and tuples of those


def make_pnr(train_number, date_mmdd, counter):
    """10-digit PNR: <train-number-hash 3><date 4><counter 3>.

    date_mmdd: 4-digit string like "0115". counter: 0..999.
    """
    if not 0 <= counter <= 999:
        raise ValueError("counter must be 0..999")
    h3 = rf_hash(str(train_number)) % 1000
    return f"{h3:03d}{date_mmdd}{counter:03d}"


class HashTable:
    _c = None

    def __init__(self, capacity=8, probing="double", tracer=None):
        if probing not in PROBING:
            raise ValueError(f"probing must be one of {PROBING}")
        self.probing = probing
        self._c = lib.hash_new(capacity, probing == "linear")
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.hash_free):
        _free(self._c)

    def _probe(self, key):
        """Yield the slots of key's probe sequence: h1, h1 + h2, h1 + 2*h2, ... (mod m)."""
        for k in range(self.bucket_count()):
            yield lib.hash_probe_slot(self._c, key, k)

    def load_factor(self):
        return len(self) / self.bucket_count()

    @property
    def resizes(self):
        return lib.hash_resizes(self._c)

    # operations --------------------------------------------------------------------
    def put(self, key, value):
        """Insert or overwrite. O(1) average."""
        lib.hash_put(self._c, key, value, on(self.tracer))

    __setitem__ = put

    def get(self, key, default=None):
        """O(1) average."""
        return lib.hash_get(self._c, key, default, on(self.tracer))

    def contains(self, key):
        return lib.hash_contains(self._c, key, on(self.tracer)) == 1

    __contains__ = contains

    def __getitem__(self, key):
        v = self.get(key, _MISSING)
        if v is _MISSING:
            raise KeyError(key)
        return v

    def delete(self, key):
        """Remove key, leaving a tombstone; returns its value or raises KeyError. O(1) average."""
        return lib.hash_delete(self._c, key, None, on(self.tracer))

    def pop(self, key, default=None):
        return lib.hash_delete(self._c, key, id(default), on(self.tracer))

    def setdefault(self, key, factory):
        """Get key, creating it with factory() if missing."""
        v = self.get(key, _MISSING)
        if v is _MISSING:
            v = factory()
            self.put(key, v)
        return v

    def items(self):
        return iter(fill(lib.hash_items, self._c, 0))

    def keys(self):
        return iter(fill(lib.hash_items, self._c, 1))

    def values(self):
        return iter(fill(lib.hash_items, self._c, 2))

    def __iter__(self):
        return self.keys()

    def __len__(self):
        return lib.hash_len(self._c)

    def bucket_count(self):
        return lib.hash_capacity(self._c)

    def probe_path(self, key):
        """The slots key's lookup visits, in order (for the Inspector)."""
        return fill(lib.hash_probe_path, self._c, key)

    def longest_probe(self):
        """Most probes any stored key needs to be found."""
        return lib.hash_longest_probe(self._c)

    def snapshot(self, max_slots=64, focus_key=None):
        cap = self.bucket_count()
        if focus_key is not None:
            path = self.probe_path(focus_key)
            shown = path[:max_slots]
        else:
            path = []
            shown = range(cap if cap < max_slots else max_slots)
        return {
            "type": "hash_table",
            "probing": self.probing,
            "size": len(self),
            "capacity": cap,
            "tombstones": lib.hash_tombstones(self._c),
            "load_factor": round(self.load_factor(), 3),
            "longest_probe": self.longest_probe() if cap <= 4096 else None,
            "probe_path": path,
            "slots": [lib.hash_describe_slot(self._c, i) for i in shown],
        }
