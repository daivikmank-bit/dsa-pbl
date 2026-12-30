"""Graph algorithms on core.graph.Graph. C code: core/c/graph.c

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

from core._lib import lib, on
from core.hash_table import HashTable
from core.tracer import tracer_or_null


def blocked_set(pairs):
    """HashTable of blocked edges from an iterable of (a, b) code pairs."""
    h = HashTable()
    for a, b in pairs:
        h.put((a, b), True)
        h.put((b, a), True)
    return h


def _table(blocked):
    return None if blocked is None else blocked._c


def bfs_fewest_changes(g, src_key, dst_key, blocked=None, tracer=None):
    """Path with the fewest edges, using a FIFO queue (circular linked list).

    On the ride graph (one edge = one train ride) fewest edges = fewest trains.
    Returns {"hops", "path", "edges"} or None.
    """
    src, dst = g.index_of(src_key), g.index_of(dst_key)
    path, edges = [], []
    hops = lib.graph_bfs(g._c, src, dst, _table(blocked), path, edges, on(tracer_or_null(tracer)))
    return None if hops < 0 else {"hops": hops, "path": path, "edges": edges}


def dfs_components(g, blocked=None, tracer=None):
    """Label connected components with a recursive DFS.

    Returns (component number per vertex as a list, number of components).
    Treats edges as undirected only if the graph is undirected.
    """
    comp = []
    count = lib.graph_components(g._c, _table(blocked), comp, on(tracer_or_null(tracer)))
    return comp, count


def unreachable_from(g, src_key, blocked=None, tracer=None):
    """Station keys that cannot be reached from src once ``blocked`` edges are closed."""
    comp, _ = dfs_components(g, blocked, tracer)
    c = comp[g.index_of(src_key)]
    return [k for v, k in enumerate(g.keys()) if comp[v] != c]
