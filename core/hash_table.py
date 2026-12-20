"""HashTable: separate chaining, power-of-two buckets, resize at load factor 0.75.

The hash function is written here (FNV-1a for strings, a 64-bit mixer for
ints, combined for tuples) so the demo can show exactly where a PNR lands.

| Method              | Average | Worst |
| ------------------- | ------- | ----- |
| put / get / delete  | O(1)    | O(n)  |
| resize (amortised)  | O(1)    | O(n)  |
| items / keys        | O(n + m) for m buckets |
Space: O(n + m).
"""

from core.tracer import tracer_or_null

MASK64 = (1 << 64) - 1
FNV_OFFSET = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
MAX_LOAD = 0.75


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


class _Entry:
    __slots__ = ("key", "value", "next")

    def __init__(self, key, value, nxt):
        self.key = key
        self.value = value
        self.next = nxt


class HashTable:
    def __init__(self, capacity=8, tracer=None):
        cap = 8
        while cap < capacity:
            cap *= 2
        self._buckets = [None] * cap
        self._size = 0
        self.resizes = 0
        self.tracer = tracer_or_null(tracer)

    def _index(self, key, cap=None):
        return rf_hash(key) & ((cap or len(self._buckets)) - 1)

    def load_factor(self):
        return self._size / len(self._buckets)

    def _resize(self, new_cap):
        old = self._buckets
        self._buckets = [None] * new_cap
        for head in old:
            e = head
            while e is not None:
                nxt = e.next
                i = self._index(e.key)
                e.next = self._buckets[i]
                self._buckets[i] = e
                e = nxt
        self.resizes += 1
        self.tracer.step("resize", capacity=new_cap)

    def put(self, key, value):
        """Insert or overwrite. O(1) average."""
        i = self._index(key)
        self.tracer.step("hash", key=str(key), bucket=i)
        e, depth = self._buckets[i], 0
        while e is not None:
            self.tracer.count("probes")
            if e.key == key:
                e.value = value
                self.tracer.step("update", bucket=i, depth=depth)
                return
            e, depth = e.next, depth + 1
        self._buckets[i] = _Entry(key, value, self._buckets[i])
        self._size += 1
        self.tracer.step("insert", bucket=i, chain=depth + 1)
        if self.load_factor() > MAX_LOAD:
            self._resize(len(self._buckets) * 2)

    def _find(self, key):
        i = self._index(key)
        self.tracer.step("hash", key=str(key), bucket=i)
        e, depth = self._buckets[i], 0
        while e is not None:
            self.tracer.count("probes")
            self.tracer.step("probe", bucket=i, depth=depth, key=str(e.key))
            if e.key == key:
                return e
            e, depth = e.next, depth + 1
        return None

    def get(self, key, default=None):
        """O(1) average."""
        e = self._find(key)
        return default if e is None else e.value

    def contains(self, key):
        return self._find(key) is not None

    __contains__ = contains

    def __getitem__(self, key):
        e = self._find(key)
        if e is None:
            raise KeyError(key)
        return e.value

    def __setitem__(self, key, value):
        self.put(key, value)

    def delete(self, key):
        """Remove key; returns its value or raises KeyError. O(1) average."""
        i = self._index(key)
        prev, e = None, self._buckets[i]
        while e is not None:
            if e.key == key:
                if prev is None:
                    self._buckets[i] = e.next
                else:
                    prev.next = e.next
                self._size -= 1
                self.tracer.step("delete", key=str(key), bucket=i)
                return e.value
            prev, e = e, e.next
        raise KeyError(key)

    def pop(self, key, default=None):
        try:
            return self.delete(key)
        except KeyError:
            return default

    def setdefault(self, key, factory):
        """Get key, creating it with factory() if missing."""
        e = self._find(key)
        if e is not None:
            return e.value
        v = factory()
        self.put(key, v)
        return v

    def items(self):
        for head in self._buckets:
            e = head
            while e is not None:
                yield e.key, e.value
                e = e.next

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
        return len(self._buckets)

    def chain_of(self, key):
        """Keys in the bucket ``key`` hashes to (for the Inspector)."""
        i = self._index(key)
        out, e = [], self._buckets[i]
        while e is not None:
            out.append(str(e.key))
            e = e.next
        return i, out

    def longest_chain(self):
        best = 0
        for head in self._buckets:
            n, e = 0, head
            while e is not None:
                n, e = n + 1, e.next
            best = max(best, n)
        return best

    def snapshot(self, max_buckets=64, focus_key=None):
        buckets = []
        if focus_key is not None:
            i, chain = self.chain_of(focus_key)
            buckets.append({"index": i, "chain": chain})
        else:
            for i, head in enumerate(self._buckets):
                if len(buckets) >= max_buckets:
                    break
                chain, e = [], head
                while e is not None:
                    chain.append(str(e.key))
                    e = e.next
                buckets.append({"index": i, "chain": chain})
        return {
            "type": "hash_table",
            "size": self._size,
            "capacity": len(self._buckets),
            "load_factor": round(self.load_factor(), 3),
            "longest_chain": self.longest_chain(),
            "buckets": buckets,
        }
