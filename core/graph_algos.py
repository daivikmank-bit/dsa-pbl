"""Graph algorithms on core.graph.Graph.

| Function                               | Time                 | Used for                       |
| -------------------------------------- | -------------------- | ------------------------------ |
| bfs_fewest_changes(g, src, dst)        | O(V + E)             | fewest trains                  |
| dfs_components(g, blocked)             | O(V + E)             | stations cut off by a block    |
| unreachable_from(g, src, blocked)      | O(V + E)             | same, from one station         |

BFS uses the lab queue (a circular linked list); DFS is recursive.
``blocked`` is a HashTable whose keys are (a, b) station-code
pairs; an edge is skipped in both directions if either order is a key.
Each function records the visit order in the tracer for the map animation.
"""

from core.hash_table import HashTable
from core.circular_queue import CircularLinkedQueue
from core.tracer import tracer_or_null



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


def bfs_fewest_changes(g, src_key, dst_key, blocked=None, tracer=None):
    """Path with the fewest edges, using a FIFO queue (circular linked list).

    On the ride graph (one edge = one train ride) fewest edges = fewest trains.
    Returns {"hops", "path", "edges"} or None.
    """
    t = tracer_or_null(tracer)
    src, dst = g.index_of(src_key), g.index_of(dst_key)
    n = g.vertex_count()
    seen = [False] * n
    depth = [0] * n
    prev_edge = [None] * n
    q = CircularLinkedQueue(tracer=t)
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
