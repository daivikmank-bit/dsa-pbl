"""HashTable: open addressing with double hashing (default) or linear probing.

Every key lives in one slot of a power-of-two array. A key's probe sequence is

    linear:  i_k = (h1 + k) mod m
    double:  i_k = (h1 + k * h2) mod m,   h2 = second hash forced odd

An odd step is coprime with a power-of-two m, so double hashing visits every
slot. Deleting leaves a tombstone, so later keys on the same probe sequence
are still found; tombstones are dropped when the table is rebuilt. The table
doubles when (keys + tombstones) / m passes 0.6.

The hash functions are written here (FNV-1a for strings, a 64-bit mixer for
ints, combined for tuples) so the demo can show exactly where a PNR lands.

| Method              | Average | Worst |
| ------------------- | ------- | ----- |
| put / get / delete  | O(1)    | O(n)  |
| resize (amortised)  | O(1)    | O(n)  |
| items / keys        | O(m) for m slots |
Space: O(m), m < 2 / 0.6 * n after a resize.
"""

from core.tracer import tracer_or_null

MASK64 = (1 << 64) - 1
FNV_OFFSET = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
MAX_LOAD = 0.6
PROBING = ("double", "linear")


def fnv1a(text):
    """64-bit FNV-1a over the UTF-8 bytes of ``text``."""
    h = FNV_OFFSET
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * FNV_PRIME) & MASK64
    return h


def mix64(x):
    """SplitMix64 finaliser: spreads the bits of an integer."""
    x &= MASK64
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK64
    return x ^ (x >> 31)


def rf_hash(key):
    """RailFix hash for str, int, bool, None and tuples of those."""
    if isinstance(key, str):
        return fnv1a(key)
    if isinstance(key, bool):
        return mix64(int(key) + 0x9E3779B97F4A7C15)
    if isinstance(key, int):
        return mix64(key)
    if key is None:
        return 0x5BD1E995
    if isinstance(key, tuple):
        h = 0x345678
        for part in key:
            h = mix64(h ^ rf_hash(part))
        return h
    raise TypeError(f"unhashable key type for HashTable: {type(key).__name__}")


def make_pnr(train_number, date_mmdd, counter):
    """10-digit PNR: <train-number-hash 3><date 4><counter 3>.

    date_mmdd: 4-digit string like "0115". counter: 0..999.
    """
    if not 0 <= counter <= 999:
        raise ValueError("counter must be 0..999")
    h3 = rf_hash(str(train_number)) % 1000
    return f"{h3:03d}{date_mmdd}{counter:03d}"


_EMPTY = None


class _Tombstone:
    __slots__ = ()

    def __repr__(self):
        return "<deleted>"


_DELETED = _Tombstone()


def second_hash(h):
    """Step for double hashing: a different mix of the same 64-bit hash, made odd."""
    return mix64(h ^ 0x9E3779B97F4A7C15) | 1


class HashTable:
    def __init__(self, capacity=8, probing="double", tracer=None):
        if probing not in PROBING:
            raise ValueError(f"probing must be one of {PROBING}")
        cap = 8
        while cap < capacity:
            cap *= 2
        self.probing = probing
        self._keys = [_EMPTY] * cap
        self._values = [None] * cap
        self._size = 0
        self._tombstones = 0
        self.resizes = 0
        self.tracer = tracer_or_null(tracer)

    # probing ---------------------------------------------------------------------
    def _probe(self, key, cap=None):
        """Yield the slots of key's probe sequence: h1, h1 + h2, h1 + 2*h2, ... (mod m)."""
        m = cap or len(self._keys)
        h = rf_hash(key)
        i = h & (m - 1)
        step = 1 if self.probing == "linear" else second_hash(h) & (m - 1)
        for _ in range(m):
            yield i
            i = (i + step) & (m - 1)

    def _locate(self, key, trace=True):
        """(slot holding key or -1, first free slot seen or -1, probes)."""
        free, probes = -1, 0
        for i in self._probe(key):
            probes += 1
            k = self._keys[i]
            if trace:
                self.tracer.count("probes")
                self.tracer.step("probe", slot=i, key=str(key), found=None if k is _EMPTY else str(k))
            if k is _EMPTY:
                return -1, (free if free >= 0 else i), probes
            if k is _DELETED:
                if free < 0:
                    free = i
            elif k == key:
                return i, free, probes
        return -1, free, probes

    def load_factor(self):
        return self._size / len(self._keys)

    def _resize(self, new_cap):
        old = [(k, v) for k, v in zip(self._keys, self._values) if k is not _EMPTY and k is not _DELETED]
        self._keys = [_EMPTY] * new_cap
        self._values = [None] * new_cap
        self._size = self._tombstones = 0
        for k, v in old:
            for i in self._probe(k):
                if self._keys[i] is _EMPTY:
                    self._keys[i], self._values[i] = k, v
                    self._size += 1
                    break
        self.resizes += 1
        self.tracer.step("resize", capacity=new_cap)

    # operations --------------------------------------------------------------------
    def put(self, key, value):
        """Insert or overwrite. O(1) average."""
        rf_hash(key)                       # reject unhashable keys before touching the table
        self.tracer.step("hash", key=str(key), slot=next(self._probe(key)), probing=self.probing)
        at, free, probes = self._locate(key)
        if at >= 0:
            self._values[at] = value
            self.tracer.step("update", slot=at, probes=probes)
            return
        if self._keys[free] is _DELETED:
            self._tombstones -= 1
        self._keys[free], self._values[free] = key, value
        self._size += 1
        self.tracer.step("insert", slot=free, probes=probes)
        if (self._size + self._tombstones) / len(self._keys) > MAX_LOAD:
            self._resize(len(self._keys) * 2)

    def _find(self, key):
        self.tracer.step("hash", key=str(key), slot=next(self._probe(key)), probing=self.probing)
        return self._locate(key)[0]

    def get(self, key, default=None):
        """O(1) average."""
        i = self._find(key)
        return default if i < 0 else self._values[i]

    def contains(self, key):
        return self._find(key) >= 0

    __contains__ = contains

    def __getitem__(self, key):
        i = self._find(key)
        if i < 0:
            raise KeyError(key)
        return self._values[i]

    def __setitem__(self, key, value):
        self.put(key, value)

    def delete(self, key):
        """Remove key, leaving a tombstone; returns its value or raises KeyError. O(1) average."""
        i = self._locate(key, trace=False)[0]
        if i < 0:
            raise KeyError(key)
        value = self._values[i]
        self._keys[i], self._values[i] = _DELETED, None
        self._size -= 1
        self._tombstones += 1
        self.tracer.step("delete", key=str(key), slot=i)
        return value

    def pop(self, key, default=None):
        try:
            return self.delete(key)
        except KeyError:
            return default

    def setdefault(self, key, factory):
        """Get key, creating it with factory() if missing."""
        i = self._find(key)
        if i >= 0:
            return self._values[i]
        v = factory()
        self.put(key, v)
        return v

    def items(self):
        for k, v in zip(self._keys, self._values):
            if k is not _EMPTY and k is not _DELETED:
                yield k, v

    def keys(self):
        for k, _ in self.items():
            yield k

    def values(self):
        for _, v in self.items():
            yield v

    def __iter__(self):
        return self.keys()

    def __len__(self):
        return self._size

    def bucket_count(self):
        return len(self._keys)

    def probe_path(self, key):
        """The slots key's lookup visits, in order (for the Inspector)."""
        path = []
        for i in self._probe(key):
            path.append(i)
            k = self._keys[i]
            if k is _EMPTY or (k is not _DELETED and k == key):
                break
        return path

    def longest_probe(self):
        """Most probes any stored key needs to be found."""
        best = 0
        for k in self.keys():
            n = len(self.probe_path(k))
            if n > best:
                best = n
        return best

    def snapshot(self, max_slots=64, focus_key=None):
        cap = len(self._keys)
        if focus_key is not None:
            path = self.probe_path(focus_key)
            shown = path[:max_slots]
        else:
            path = []
            shown = list(range(cap if cap < max_slots else max_slots))
        slots = []
        for i in shown:
            k = self._keys[i]
            slots.append({"index": i,
                          "key": None if k is _EMPTY else ("<deleted>" if k is _DELETED else str(k)),
                          "state": "empty" if k is _EMPTY else ("deleted" if k is _DELETED else "used")})
        return {
            "type": "hash_table",
            "probing": self.probing,
            "size": self._size,
            "capacity": cap,
            "tombstones": self._tombstones,
            "load_factor": round(self.load_factor(), 3),
            "longest_probe": self.longest_probe() if cap <= 4096 else None,
            "probe_path": path,
            "slots": slots,
        }
