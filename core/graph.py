"""Graph: adjacency lists of edges (the station network). C code: core/c/graph.c

Vertices are numbered 0..V-1; a hash table maps station code -> number.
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

from core._lib import fill, lib
from core.tracer import tracer_or_null


class Edge:
    """The details of one edge; the C graph links these into its adjacency lists."""

    __slots__ = ("src", "to", "km", "minutes", "fare", "train", "data")

    def __init__(self, src, to, km=0, minutes=0, fare=0, train=None, data=None):
        self.src = src
        self.to = to
        self.km = km
        self.minutes = minutes
        self.fare = fare
        self.train = train
        self.data = data

    def as_dict(self, g):
        return {"from": g.key_of(self.src), "to": g.key_of(self.to), "km": self.km,
                "minutes": self.minutes, "fare": self.fare, "train": self.train}


class Graph:
    _c = None

    def __init__(self, directed=False, tracer=None):
        self.directed = directed
        self._edges = 0
        self._c = lib.graph_new()
        self.tracer = tracer_or_null(tracer)

    def __del__(self, _free=lib.graph_free):
        _free(self._c)

    def add_vertex(self, key, data=None):
        return lib.graph_add_vertex(self._c, key, data)

    def index_of(self, key):
        v = lib.graph_find(self._c, key)
        if v < 0:
            raise KeyError(key)
        return v

    def has_vertex(self, key):
        return lib.graph_find(self._c, key) >= 0

    def key_of(self, v):
        return lib.graph_key(self._c, v)

    def data_of(self, v):
        return lib.graph_data(self._c, v)

    def _link(self, a, b, **attrs):
        e = Edge(a, b, **attrs)
        lib.graph_link(self._c, a, b, e)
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
        return iter(fill(lib.graph_neighbours, self._c, v))

    def has_edge(self, a_key, b_key):
        return bool(lib.graph_has_edge(self._c, self.index_of(a_key), self.index_of(b_key)))

    def degree(self, v):
        return len(fill(lib.graph_neighbours, self._c, v))

    def vertex_count(self):
        return lib.graph_len(self._c)

    def edge_count(self):
        return self._edges

    def keys(self):
        return fill(lib.graph_keys, self._c)

    def edges(self):
        """Every edge once (undirected edges reported from the lower index)."""
        return iter(fill(lib.graph_edges, self._c, bool(self.directed)))

    def snapshot(self, highlight=None):
        keys = self.keys()
        return {
            "type": "graph",
            "directed": self.directed,
            "vertices": [{"id": k} for k in keys],
            "edges": [{"a": keys[e.src], "b": keys[e.to], "km": e.km,
                       "minutes": e.minutes, "train": e.train} for e in self.edges()],
            "highlight": highlight or {},
        }
