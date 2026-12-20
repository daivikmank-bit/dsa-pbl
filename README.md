# RailFix

An IRCTC-style train booking system where every fix is built on a hand-written
data structure. See [imp_plan.md](imp_plan.md) for the full plan.

## Layout

| Folder     | What                                                          |
| ---------- | ------------------------------------------------------------- |
| `core/`    | Hand-written data structures (the graded part) + `tracer.py`  |
| `engine/`  | Catalog, SearchService, InventoryService (more in week 3)     |
| `api/`     | FastAPI routers (week 3)                                      |
| `data/`    | Seed JSON: 40 stations, 69 tracks, 25 trains, fare rules      |
| `scripts/` | `generate_seed.py` (trains + fare rules, seed 42)             |
| `tests/`   | pytest + hypothesis                                           |
| `web/`     | React + Vite + TypeScript UI with the DS Inspector drawer     |

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest            # all tests

cd web && npm install && npm run dev   # UI on http://localhost:5173
```

## Rules for `core/`

- No `heapq`, `bisect`, `collections`, `sortedcontainers`, `sorted()` or `.sort()`
  (enforced by `tests/core/test_rules.py`).
- Every class has `snapshot()` (JSON for the Inspector) and reports steps to a `Tracer`.
- Every method's time complexity is in the class docstring.

## Progress

- [x] Week 1: Tracer, stack, queues, circular queue, deque + rate limiter, route list,
  seat matrix, bit array, hash table (+ PNR), min/max heap, indexed PQ, BST, AVL, trie,
  merge sort / binary search, station + track seed, React shell with routing, CI
- [x] Week 2: B+ tree (with delete), lazy segment tree, Fenwick, interval tree (augmented AVL),
  n-ary tree, shunting-yard + expression tree; graph, Dijkstra, BFS, DFS, Floyd–Warshall;
  seat-group backtracking; trains + fare seed; SearchService (autocomplete, direct trains,
  connecting routes) and InventoryService (segment-wise berths, best fit, double-booking test)
- [ ] Week 3: Allocation, Fare, Booking, Waitlist services; API routers; first screens wired

## Notes for the viva

- The segment tree's `query_max` is a fast O(log n) sold-out check. Free seats can be
  fragmented (berth A sold for the first half, berth B for the second), so a count below
  capacity is an upper bound; the berth bit-array scan picks the real berth.
  `test_fragmentation_is_caught_by_berth_scan` shows this.
- Connecting routes use a "ride graph": one edge per train ride between any two stops of
  the same train. Fewest changes = fewest edges (BFS). Fastest adds 60 min per ride;
  cheapest adds the ₹20 reservation charge per ticket. Ride times are typical times;
  connection timings on a specific date are not checked yet.
