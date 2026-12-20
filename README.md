# RailFix

An IRCTC-style train booking system where every fix is built on a hand-written
data structure. See [imp_plan.md](imp_plan.md) for the full plan.

## Layout

| Folder     | What                                                          |
| ---------- | ------------------------------------------------------------- |
| `core/`    | Hand-written data structures (the graded part) + `tracer.py`  |
| `engine/`  | Search, Inventory, Allocation, Fare, Booking, Waitlist services |
| `api/`     | FastAPI app and routers (`/docs` for the API explorer)        |
| `data/`    | Seed JSON: 40 stations, 69 tracks, 25 trains, fare rules, 3,000 bookings, demo scenarios |
| `scripts/` | `generate_seed.py` (seed 42; `--bookings` also writes bookings + demo scenarios), `bench.py`, `cli.py` |
| `docs/`    | [Demo day script and checklist](docs/demo_day.md), [complexity table](docs/complexity_table.md), [benchmarks](docs/benchmarks.md) |
| `tests/`   | pytest + hypothesis                                           |
| `web/`     | React + Vite + TypeScript UI with the DS Inspector drawer     |

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest            # all tests

.venv/bin/uvicorn api.main:app --reload     # API on http://localhost:8000 (docs at /docs)
cd web && npm install && npm run dev   # UI on http://localhost:5173 (calls /api -> :8000)

.venv/bin/python scripts/cli.py demo   # book -> waitlist -> cancel -> promote, in the terminal

.venv/bin/python scripts/generate_seed.py --bookings   # regenerate data/ (same output every time)
curl -X POST localhost:8000/demo/reset              # back to the seeded state before a demo

.venv/bin/python scripts/bench.py      # timings at 1k/10k/100k -> data/bench_results.json + docs/ (~10 s)
```

The API loads `data/bookings_seed.json` at start-up (about 1 s). `GET /demo/scenarios`
lists the demo steps with the PNRs to use (the 2A ticket to cancel, the waiting passengers).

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
- [x] Week 4: Booking stepper (train → passengers → fare → confirm → ticket, back = stack pop),
  PNR status with cancel and live RAC/WL columns; Inspector renderers (array, stack, heap,
  tree, list, graph, recursion) with Step/Play; Tatkal simulator (min-heap event clock,
  sliding-window limiter, circular-queue waiting room); AdminService
- [x] Week 5: Tatkal Arena (race vs fair queue side by side, charts); Admin (Fenwick revenue
  chart, B+ tree range scan, platform timeline on interval trees, track blocking with DFS,
  AVL vs BST train index, zone tree, undo stack); berth picking from the coach map;
  3,000 seeded bookings and the scripted demo (`tests/engine/test_demo_script.py`)
- [x] Week 6: `scripts/bench.py` (each structure vs a plain-list version at 1k/10k/100k, AVL vs
  BST on sorted inserts), Complexity screen with log-scale charts and a printable table,
  [demo day script and checklist](docs/demo_day.md)
- [ ] Still for people, not code: rehearse three times, record the backup video, print the
  complexity table, re-run `bench.py` on the demo laptop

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
- Tatkal: race mode picks random winners among everyone who clicked in each 100 ms tick, so
  bots that send 20 requests a second win most seats. Fair mode flags anyone over 4 requests
  per second (deque sliding window) and gives each person one token in a circular-queue
  waiting room. About 15% of bots throttle themselves to look human; they get one token each,
  like a person, which is why fair mode still lets ~10% of seats go to bots.
- Platforms: one interval tree per platform. A new train goes on the least busy platform
  with no overlapping interval (O(log n) overlap query per platform).
