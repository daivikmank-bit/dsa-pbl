"""Graph: adjacency lists of edges (the station network).

Vertices are numbered 0..V-1; a HashTable maps station code -> number.
Each vertex keeps a singly linked list of outgoing edges. Parallel edges are
allowed (two trains between the same pair of stations are two edges).

| Method                    | Time            |
| ------------------------- | --------------- |
| add_vertex                | O(1) amortised  |
| add_edge                  | O(1)            |
| index_of(key)             | O(1) average    |
| neighbours(v)             | O(deg v)        |
| has_edge(a, b)            | O(deg a)        |
Space: O(V + E).
"""

from core.hash_table import HashTable
from core.tracer import tracer_or_null


class Edge:
    __slots__ = ("src", "to", "km", "minutes", "fare", "train", "data", "next")

    def __init__(self, src, to, km=0, minutes=0, fare=0, train=None, data=None):
        self.src = src
        self.to = to
        self.km = km
        self.minutes = minutes
        self.fare = fare
        self.train = train
        self.data = data
        self.next = None

    def as_dict(self, g):
        return {"from": g.key_of(self.src), "to": g.key_of(self.to), "km": self.km,
                "minutes": self.minutes, "fare": self.fare, "train": self.train}


class Graph:
    def __init__(self, directed=False, tracer=None):
        self.directed = directed
        self._keys = [None] * 8
        self._data = [None] * 8
        self._heads = [None] * 8
        self._n = 0
        self._edges = 0
        self._index = HashTable()
        self.tracer = tracer_or_null(tracer)

    def _grow(self):
        cap = len(self._keys) * 2
        for name in ("_keys", "_data", "_heads"):
            old, new = getattr(self, name), [None] * cap
            for i in range(self._n):
                new[i] = old[i]
            setattr(self, name, new)

    def add_vertex(self, key, data=None):
        existing = self._index.get(key)
        if existing is not None:
            return existing
        if self._n == len(self._keys):
            self._grow()
        v = self._n
        self._keys[v], self._data[v] = key, data
        self._index.put(key, v)
        self._n += 1
        return v

    def index_of(self, key):
        v = self._index.get(key)
        if v is None:
            raise KeyError(key)
        return v

    def has_vertex(self, key):
        return key in self._index

    def key_of(self, v):
        return self._keys[v]

    def data_of(self, v):
        return self._data[v]

    def _link(self, a, b, **attrs):
        e = Edge(a, b, **attrs)
        e.next = self._heads[a]
        self._heads[a] = e
        return e

    def add_edge(self, a_key, b_key, km=0, minutes=0, fare=0, train=None, data=None):
        a = self.add_vertex(a_key)
        b = self.add_vertex(b_key)
        e = self._link(a, b, km=km, minutes=minutes, fare=fare, train=train, data=data)
        if not self.directed:
            self._link(b, a, km=km, minutes=minutes, fare=fare, train=train, data=data)
        self._edges += 1
        return e

    def neighbours(self, v):
        e = self._heads[v]
        while e is not None:
            yield e
            e = e.next

    def has_edge(self, a_key, b_key):
        a, b = self.index_of(a_key), self.index_of(b_key)
        for e in self.neighbours(a):
            if e.to == b:
                return True
        return False

    def degree(self, v):
        d = 0
        for _ in self.neighbours(v):
            d += 1
        return d

    def vertex_count(self):
        return self._n

    def edge_count(self):
        return self._edges

    def keys(self):
        return [self._keys[i] for i in range(self._n)]

    def edges(self):
        """Every edge once (undirected edges reported from the lower index)."""
        for v in range(self._n):
            for e in self.neighbours(v):
                if self.directed or e.src < e.to:
                    yield e

    def snapshot(self, highlight=None):
        return {
            "type": "graph",
            "directed": self.directed,
            "vertices": [{"id": self._keys[i]} for i in range(self._n)],
            "edges": [{"a": self._keys[e.src], "b": self._keys[e.to], "km": e.km,
                       "minutes": e.minutes, "train": e.train} for e in self.edges()],
            "highlight": highlight or {},
        }
