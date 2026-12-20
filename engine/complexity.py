"""The complexity table: one row per data structure and what RailFix uses it for.

Single source for the printable table (docs/complexity_table.md, written by
scripts/bench.py) and for the Complexity screen (GET /bench).
"""

TABLE = [
    # (structure, file, where in RailFix, operations with time, space)
    ("Stack", "core/stack.py", "Booking steps and Back; admin undo",
     "push / pop / peek O(1)", "O(n)"),
    ("Circular queue", "core/circular_queue.py", "Tatkal waiting room tokens",
     "enqueue / dequeue O(1); full when n = capacity", "O(capacity)"),
    ("Linked queue", "core/queue.py", "RAC queue and general waitlist",
     "enqueue / dequeue O(1); remove by PNR O(n)", "O(n)"),
    ("Deque + sliding window", "core/deque.py", "Tatkal rate limiter (4 requests per second)",
     "push / pop at both ends O(1); allow() amortised O(1)", "O(window)"),
    ("Doubly linked list", "core/linked_list.py", "A train's route (stops in order)",
     "append_stop / insert_after / remove O(1); find / index_of O(n)", "O(n)"),
    ("2-D array", "core/array2d.py", "Coach × berth seat matrix",
     "get / set O(1); row view O(b)", "O(c·b)"),
    ("Bit array", "core/bitarray.py", "Which route segments a berth is sold for",
     "get / set / clear O(1); set_range / any_in / all_in O(k / word)", "O(segments)"),
    ("Hash table (chaining, FNV-1a)", "core/hash_table.py", "PNR lookup; stations; stop index",
     "put / get / delete O(1) average, O(n) worst; resize O(n) amortised O(1)", "O(n)"),
    ("Min / max binary heap", "core/binary_heap.py",
     "Lower-berth pick; quota waitlist; Tatkal event clock",
     "push / pop O(log n); peek O(1); heapify O(n)", "O(n)"),
    ("Indexed priority queue", "core/indexed_pq.py", "Dijkstra frontier (update when a shorter path is found)",
     "push / pop / update priority O(log n); contains O(1)", "O(n)"),
    ("Binary search tree", "core/bst.py", "Train index baseline (shows the skew)",
     "insert / search O(h): O(log n) random, O(n) sorted input", "O(n)"),
    ("AVL tree", "core/avl_tree.py", "Train index by number",
     "insert / delete / search O(log n); range O(log n + k)", "O(n)"),
    ("Trie", "core/trie.py", "Station autocomplete and one-typo fuzzy search",
     "insert O(L); prefix O(L + k); fuzzy O(26·L·nodes visited)", "O(total chars)"),
    ("B+ tree (order 4)", "core/bplus_tree.py", "Bookings by (date, PNR); date-range reports",
     "insert / delete / search O(log n); range O(log n + k) via leaf links", "O(n)"),
    ("Segment tree (lazy, max/min)", "core/segment_tree.py", "Berths sold per route segment",
     "range_add / query_max O(log n); build O(n)", "O(n)"),
    ("Fenwick tree", "core/fenwick_tree.py", "Bookings and revenue per day",
     "update / prefix_sum / range_sum O(log n); build O(n)", "O(n)"),
    ("Interval tree (augmented AVL)", "core/interval_tree.py", "Platform slots; clash check",
     "insert / delete O(log n); any overlap O(log n); all overlaps O(log n + k)", "O(n)"),
    ("N-ary tree", "core/nary_tree.py", "Zone → division → station hierarchy",
     "add child O(1); find / walk O(n)", "O(n)"),
    ("Expression tree", "core/expression_tree.py", "Fare formulas (shunting-yard parse)",
     "parse O(t); evaluate O(t) for t tokens", "O(t)"),
    ("Graph (adjacency list)", "core/graph.py", "Stations and tracks; ride graph",
     "add edge O(1); neighbours O(deg)", "O(V + E)"),
    ("Dijkstra", "core/graph_algos.py", "Fastest and cheapest routes",
     "O((V + E) log V) with the indexed priority queue", "O(V)"),
    ("BFS", "core/graph_algos.py", "Fewest changes", "O(V + E)", "O(V)"),
    ("DFS (recursive)", "core/graph_algos.py", "Stations cut off by a blocked track",
     "O(V + E)", "O(V) call stack"),
    ("Floyd–Warshall", "core/graph_algos.py", "Rail distance table for fares",
     "O(V³) once at start-up; lookup O(1)", "O(V²)"),
    ("Merge sort", "core/sorting.py", "Sorting search results", "O(n log n), stable", "O(n)"),
    ("Binary search", "core/sorting.py", "First departure after a time", "O(log n)", "O(1)"),
    ("Backtracking", "core/backtracking.py", "Seat a family together",
     "O(b^p) worst case, pruned by bay", "O(p) call stack"),
]

COLUMNS = ["structure", "file", "used_for", "operations", "space"]

# inspector payload "structure" ids each row describes (space-separated)
IDS = {'Stack': 'stack', 'Circular queue': 'circular_queue', 'Linked queue': 'queue', 'Deque + sliding window': 'deque', 'Doubly linked list': 'linked_list', '2-D array': 'seat_matrix', 'Bit array': 'bit_array', 'Hash table (chaining, FNV-1a)': 'hash_table', 'Min / max binary heap': 'min_heap max_heap', 'Indexed priority queue': 'indexed_pq', 'Binary search tree': 'bst', 'AVL tree': 'avl_tree', 'Trie': 'trie', 'B+ tree (order 4)': 'bplus_tree', 'Segment tree (lazy, max/min)': 'segment_tree', 'Fenwick tree': 'fenwick_tree', 'Interval tree (augmented AVL)': 'interval_tree', 'N-ary tree': 'nary_tree', 'Expression tree': 'expression_tree', 'Graph (adjacency list)': 'graph', 'Dijkstra': 'dijkstra', 'BFS': 'bfs', 'DFS (recursive)': 'dfs', 'Floyd–Warshall': 'floyd_warshall', 'Merge sort': 'merge_sort', 'Binary search': 'binary_search', 'Backtracking': 'backtracking'}


def rows():
    return [dict(zip(COLUMNS, r), ids=IDS.get(r[0], "").split()) for r in TABLE]
