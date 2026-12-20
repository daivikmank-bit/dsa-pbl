# RailFix

An IRCTC-style train booking system where every fix is built on a hand-written
data structure. See [imp_plan.md](imp_plan.md) for the full plan.

## Layout

| Folder     | What                                                          |
| ---------- | ------------------------------------------------------------- |
| `core/`    | Hand-written data structures (the graded part) + `tracer.py`  |
| `engine/`  | Search, Inventory, Allocation, Fare, Booking, Waitlist services |
| `api/`     | FastAPI app and routers (`/docs` for the API explorer)        |
| `data/`    | Seed JSON: 40 stations, 69 tracks, 25 trains, fare rules      |
| `scripts/` | `generate_seed.py` (trains + fare rules, seed 42), `cli.py`    |
| `tests/`   | pytest + hypothesis                                           |
| `web/`     | React + Vite + TypeScript UI with the DS Inspector drawer     |

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest            # all tests

.venv/bin/uvicorn api.main:app --reload     # API on http://localhost:8000 (docs at /docs)
cd web && npm install && npm run dev   # UI on http://localhost:5173 (calls /api -> :8000)

.venv/bin/python scripts/cli.py demo   # book -> waitlist -> cancel -> promote, in the terminal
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
- [x] Week 3: AllocationService (lower-berth min-heap, group backtracking), FareService
  (expression tree, Floyd–Warshall), BookingService (PNR hash table, B+ tree by date, Fenwick
  per day, booking sessions on a stack), WaitlistService (RAC queue, quota max-heap, general
  queue, segment-wise promotion); FastAPI routers for stations, trains, coach, routes, booking,
  PNR, waitlist, demo reset; Search, Results and Coach screens wired to the API
- [ ] Week 4: Booking flow and PNR/waitlist screens; Inspector renderers; Tatkal simulator; admin

## Notes for the viva

- A train "run" is identified by the date it left its origin. Boarding at Pune on the 16th
  can be the same run as boarding at Delhi on the 15th; inventory and waitlists are kept
  per run, so both passengers compete for the same berths.
- Promotion is segment-wise: a waiting passenger whose stretch does not fit the freed berth
  is skipped, not blocking those behind (see `test_segment_wise_promotion_...`).
- RAC is a capped count of waiting passengers (2 per Sleeper/3A coach, 1 per 2A coach);
  RailFix does not model two passengers sharing a side-lower berth.

- The segment tree's `query_max` is a fast O(log n) sold-out check. Free seats can be
  fragmented (berth A sold for the first half, berth B for the second), so a count below
  capacity is an upper bound; the berth bit-array scan picks the real berth.
  `test_fragmentation_is_caught_by_berth_scan` shows this.
- Connecting routes use a "ride graph": one edge per train ride between any two stops of
  the same train. Fewest changes = fewest edges (BFS). Fastest adds 60 min per ride;
  cheapest adds the ₹20 reservation charge per ticket. Ride times are typical times;
  connection timings on a specific date are not checked yet.
