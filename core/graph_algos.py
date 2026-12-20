"""Graph algorithms on core.graph.Graph.

| Function                               | Time                 | Used for                       |
| -------------------------------------- | -------------------- | ------------------------------ |
| dijkstra(g, src, dst, weight)          | O((V + E) log V)     | fastest / cheapest route       |
| bfs_fewest_changes(g, src, dst)        | O(V + E)             | fewest trains                  |
| dfs_components(g, blocked)             | O(V + E)             | stations cut off by a block    |
| unreachable_from(g, src, blocked)      | O(V + E)             | same, from one station         |
| floyd_warshall(g, weight)              | O(V^3)               | all-pairs distance table       |

``weight`` is an edge attribute name ("minutes", "km", "fare") or a function
edge -> number. ``blocked`` is a HashTable whose keys are (a, b) station-code
pairs; an edge is skipped in both directions if either order is a key.
Each function records the visit order in the tracer for the map animation.
"""

from core.hash_table import HashTable
from core.indexed_pq import IndexedPriorityQueue
from core.queue import LinkedQueue
from core.tracer import tracer_or_null

INF = float("inf")


def _weight_fn(weight):
    if callable(weight):
        return weight
    return lambda e: getattr(e, weight)


def blocked_set(pairs):
    """HashTable of blocked edges from an iterable of (a, b) code pairs."""
    h = HashTable()
    for a, b in pairs:
        h.put((a, b), True)
        h.put((b, a), True)
    return h


def _is_blocked(g, e, blocked):
    return blocked is not None and (g.key_of(e.src), g.key_of(e.to)) in blocked


def _path(g, prev_edge, src, dst):
    """Walk prev_edge back from dst; returns (vertex keys, edges)."""
    edges = []
    v = dst
    while v != src:
        e = prev_edge[v]
        edges.append(e)
        v = e.src
    edges.reverse()
    keys = [g.key_of(src)] + [g.key_of(e.to) for e in edges]
    return keys, edges


def dijkstra(g, src_key, dst_key, weight="minutes", blocked=None, tracer=None):
    """Shortest path by non-negative weight using an indexed priority queue.

    Returns {"distance", "path": [keys], "edges": [Edge], "settled": n} or
    None if dst is unreachable.
    """
    t = tracer_or_null(tracer)
    w = _weight_fn(weight)
    src, dst = g.index_of(src_key), g.index_of(dst_key)
    n = g.vertex_count()
    dist = [INF] * n
    prev_edge = [None] * n
    done = [False] * n
    dist[src] = 0
    pq = IndexedPriorityQueue(tracer=t)
    pq.push(src, 0)
    settled = 0
    while not pq.is_empty():
        u, d = pq.pop()
        done[u] = True
        settled += 1
        t.step("settle", node=g.key_of(u), dist=d)
        if u == dst:
            break
        for e in g.neighbours(u):
            if done[e.to] or _is_blocked(g, e, blocked):
                continue
            ew = w(e)
            if ew < 0:
                raise ValueError("Dijkstra needs non-negative weights")
            nd = d + ew
            t.count("relaxations")
            if nd < dist[e.to]:
                dist[e.to] = nd
                prev_edge[e.to] = e
                pq.push_or_update(e.to, nd)
                t.step("relax", node=g.key_of(e.to), via=g.key_of(u), dist=nd,
                       train=e.train)
    if dist[dst] == INF:
        return None
    keys, edges = _path(g, prev_edge, src, dst)
    t.step("path", nodes=keys)
    return {"distance": dist[dst], "path": keys, "edges": edges, "settled": settled}


def bfs_fewest_changes(g, src_key, dst_key, blocked=None, tracer=None):
    """Path with the fewest edges, using a FIFO queue.

    On the ride graph (one edge = one train ride) fewest edges = fewest trains.
    Returns {"hops", "path", "edges"} or None.
    """
    t = tracer_or_null(tracer)
    src, dst = g.index_of(src_key), g.index_of(dst_key)
    n = g.vertex_count()
    seen = [False] * n
    depth = [0] * n
    prev_edge = [None] * n
    q = LinkedQueue(tracer=t)
    q.enqueue(src)
    seen[src] = True
    while not q.is_empty():
        u = q.dequeue()
        t.step("visit", node=g.key_of(u), depth=depth[u])
        if u == dst:
            keys, edges = _path(g, prev_edge, src, dst)
            t.step("path", nodes=keys)
            return {"hops": depth[u], "path": keys, "edges": edges}
        for e in g.neighbours(u):
            if not seen[e.to] and not _is_blocked(g, e, blocked):
                seen[e.to] = True
                depth[e.to] = depth[u] + 1
                prev_edge[e.to] = e
                q.enqueue(e.to)
                t.step("discover", node=g.key_of(e.to), via=g.key_of(u))
    return None


def dfs_components(g, blocked=None, tracer=None):
    """Label connected components with a recursive DFS.

    Returns (component number per vertex as a list, number of components).
    Treats edges as undirected only if the graph is undirected.
    """
    t = tracer_or_null(tracer)
    n = g.vertex_count()
    comp = [-1] * n
    count = 0

    def visit(u, c, depth):
        comp[u] = c
        t.step("enter", node=g.key_of(u), component=c, depth=depth)
        for e in g.neighbours(u):
            if comp[e.to] == -1 and not _is_blocked(g, e, blocked):
                visit(e.to, c, depth + 1)
        t.step("leave", node=g.key_of(u), depth=depth)

    for v in range(n):
        if comp[v] == -1:
            visit(v, count, 0)
            count += 1
    return comp, count


def unreachable_from(g, src_key, blocked=None, tracer=None):
    """Station keys that cannot be reached from src once ``blocked`` edges are closed."""
    comp, _ = dfs_components(g, blocked, tracer)
    c = comp[g.index_of(src_key)]
    return [g.key_of(v) for v in range(g.vertex_count()) if comp[v] != c]


class AllPairs:
    """Result of Floyd–Warshall: flat V*V distance and next-hop tables."""

    def __init__(self, g, dist, nxt):
        self.g = g
        self.n = g.vertex_count()
        self._dist = dist
        self._next = nxt

    def distance(self, a_key, b_key):
        a, b = self.g.index_of(a_key), self.g.index_of(b_key)
        return self._dist[a * self.n + b]

    def path(self, a_key, b_key):
        a, b = self.g.index_of(a_key), self.g.index_of(b_key)
        if self._next[a * self.n + b] == -1:
            return None
        out = [a_key]
        while a != b:
            a = self._next[a * self.n + b]
            out.append(self.g.key_of(a))
        return out

    def snapshot(self, keys=None):
        keys = keys or self.g.keys()
        idx = [self.g.index_of(k) for k in keys]
        return {"type": "grid", "row_labels": keys, "col_labels": keys,
                "cells": [[self._dist[i * self.n + j] for j in idx] for i in idx]}


def floyd_warshall(g, weight="km", tracer=None):
    """All-pairs shortest distances. O(V^3) time, O(V^2) space."""
    t = tracer_or_null(tracer)
    w = _weight_fn(weight)
    n = g.vertex_count()
    dist = [INF] * (n * n)
    nxt = [-1] * (n * n)
    for v in range(n):
        dist[v * n + v] = 0
        nxt[v * n + v] = v
        for e in g.neighbours(v):
            ew = w(e)
            if ew < dist[v * n + e.to]:
                dist[v * n + e.to] = ew
                nxt[v * n + e.to] = e.to
    for k in range(n):
        for i in range(n):
            dik = dist[i * n + k]
            if dik == INF:
                continue
            for j in range(n):
                cand = dik + dist[k * n + j]
                if cand < dist[i * n + j]:
                    dist[i * n + j] = cand
                    nxt[i * n + j] = nxt[i * n + k]
        t.step("via", node=g.key_of(k))
    return AllPairs(g, dist, nxt)
