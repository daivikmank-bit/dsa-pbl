"""The complexity table: one row per data structure and what RailFix uses it for.

Single source for the printable table (docs/complexity_table.md, written by
scripts/bench.py) and for the Complexity screen (GET /bench).
"""

TABLE = [
    # (structure, lab programme, file, where in RailFix, operations with time, space)
    # --- the lab programmes -------------------------------------------------------------
    ("Stack: infix to postfix", "Lab 1", "core/stack.py",
     "Fare formulas: infix → postfix with an operator stack (core/expression_tree.py); booking steps and Back; "
     "admin undo",
     "push / pop / peek O(1); infix → postfix O(t) for t tokens", "O(t)"),
    ("Prefix expression evaluation", "Lab 2", "core/expression_tree.py",
     "Every fare is evaluated again from its prefix form with an operand stack and must match the tree",
     "to_prefix O(t); evaluate_prefix O(t), scanning right to left", "O(t)"),
    ("Messaging system", "Lab 3", "core/messaging.py",
     "Booking, cancellation and promotion messages: outbox queue → one inbox queue per PNR",
     "send O(1); deliver O(1) per message; inbox O(m)", "O(messages), 20 per PNR"),
    ("Queue using circular linked list", "Lab 5", "core/circular_queue.py",
     "RAC and general waitlist; Tatkal waiting room and rate limiter; BFS frontier; messaging",
     "enqueue / dequeue / peek O(1) (tail pointer only); remove / position O(n)", "O(n)"),
    ("Hash table (double hashing / linear probing)", "Lab 6", "core/hash_table.py",
     "PNR lookup; sessions; stop index; waitlist states; message inboxes",
     "put / get / delete O(1) average, O(n) worst; tombstone delete; resize at load 0.6", "O(m) slots"),
    ("Priority queue (binary heap)", "Lab 7", "core/binary_heap.py",
     "Lower berths for seniors; quota waitlist; berth holds by expiry; Tatkal event clock; heap sort",
     "push / pop O(log n); peek O(1); heapify O(n); heap sort O(n log n)", "O(n)"),
    ("Expression tree", "Lab 8", "core/expression_tree.py",
     "Fare formula tree: built from postfix, evaluated post-order, printed as prefix and infix",
     "build O(t); evaluate O(t); traversals O(t)", "O(t)"),
    ("Binary tree operations", "Lab 9", "core/binary_tree.py",
     "Zone → division → station hierarchy as a binary tree (left child, right sibling)",
     "pre / in / post / level-order O(n); height, leaf count O(n); path O(n)", "O(n)"),
    ("Binary search tree", "Lab 10", "core/bst.py",
     "Train index; bookings by (date, PNR); station search; departures by time; platform slots",
     "insert / search / delete O(h); floor / ceiling O(h); range O(h + k); build_balanced → h = log n", "O(n)"),
    # --- supporting structures kept ---------------------------------------------------
    ("Doubly linked list", "Supporting", "core/linked_list.py", "A train's route (stops in order)",
     "append_stop / insert_after / remove O(1); find / index_of O(n)", "O(n)"),
    ("2-D array", "Supporting", "core/array2d.py", "Coach × berth seat matrix",
     "get / set O(1); row view O(b)", "O(c·b)"),
    ("Bit array", "Supporting", "core/bitarray.py", "Which route segments a berth is sold for",
     "get / set / clear O(1); set_range / any_in / all_in O(k) for k segments", "O(segments)"),
    ("Segment tree (lazy, max/min)", "Supporting", "core/segment_tree.py", "Berths sold per route segment",
     "range_add / query_max O(log n); build O(n)", "O(n)"),
    ("Graph (adjacency list)", "Supporting", "core/graph.py", "Stations and tracks; ride graph",
     "add edge O(1); neighbours O(deg)", "O(V + E)"),
    ("BFS", "Supporting", "core/graph_algos.py", "Connecting route with the fewest changes (lab queue)",
     "O(V + E)", "O(V)"),
    ("DFS (recursive)", "Supporting", "core/graph_algos.py", "Stations cut off by a blocked track",
     "O(V + E)", "O(V) call stack"),
    ("Backtracking", "Supporting", "core/backtracking.py", "Seat a family together",
     "O(b^p) worst case, pruned by bay", "O(p) call stack"),
]

COLUMNS = ["structure", "lab", "file", "used_for", "operations", "space"]

# inspector payload "structure" ids each row describes (space-separated)
IDS = {
    "Stack: infix to postfix": "stack",
    "Queue using circular linked list": "circular_queue queue",
    "Hash table (double hashing / linear probing)": "hash_table",
    "Priority queue (binary heap)": "min_heap max_heap heap_sort",
    "Expression tree": "expression_tree",
    "Binary tree operations": "binary_tree",
    "Binary search tree": "bst",
    "Messaging system": "messaging",
    "Doubly linked list": "linked_list",
    "2-D array": "seat_matrix",
    "Bit array": "bit_array",
    "Segment tree (lazy, max/min)": "segment_tree",
    "Graph (adjacency list)": "graph",
    "BFS": "bfs",
    "DFS (recursive)": "dfs",
    "Backtracking": "backtracking",
}


def rows():
    return [dict(zip(COLUMNS, r), ids=IDS.get(r[0], "").split()) for r in TABLE]
