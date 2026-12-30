# RailFix

An IRCTC-style train booking system where every fix is built on a hand-written
data structure. See [imp_plan.md](imp_plan.md) for the full plan.

## Lab programmes in the project

The structures follow the Data Structures lab list (AY 2026). Where each one is used:

| Lab | Programme | Where in RailFix |
| --- | --------- | ---------------- |
| 1 | Infix to postfix using a stack | Fare formulas are converted with an operator stack (`core/stack.py`, `core/expression_tree.py`); booking Back and admin undo are stacks |
| 2 | Evaluation of a prefix expression | Every fare is also evaluated from its prefix form and must match the tree (`evaluate_prefix`) |
| 3 | Messaging system | Book / cancel / promote messages: outbox queue → bounded inbox per PNR (`core/messaging.py`, PNR screen) |
| 5 | Queue using a circular linked list | Waitlist and RAC, BFS, Tatkal waiting room and rate limiter (`core/circular_queue.py`) |
| 6 | Double hashing (and linear probing) | PNR table, station groups, platforms: open addressing with tombstones (`core/hash_table.py`) |
| 7 | Priority queue operations | Priority-quota waitlist (max-heap), hold expiry and Tatkal clock (min-heap), heap sort for every ordering (`core/binary_heap.py`) |
| 8 | Expression tree | Fare rules (`core/expression_tree.py`) |
| 9 | Binary tree operations | Zone → division → station hierarchy stored as left-child/right-sibling, with all four traversals (`core/binary_tree.py`) |
| 10 | Binary search tree operations | Train index (built middle key first), station search (prefix = key range), bookings by date, platform slots, first departure after a time (`core/bst.py`) |

Lab 4 (polynomials) is not used. Kept as supporting structures: segment tree and berth bit
array (seat inventory), graph with BFS/DFS (routes, track blocking), doubly linked route list,
backtracking (group seating).

## Layout

| Folder     | What                                                          |
| ---------- | ------------------------------------------------------------- |
| `core/c/`  | Hand-written data structures in C (the graded part)           |
| `core/`    | Thin Python wrappers over the C code + `tracer.py`            |
| `engine/`  | Search, Inventory, Allocation, Fare, Booking, Waitlist services |
| `api/`     | FastAPI app and routers (`/docs` for the API explorer)        |
| `db/`      | SQLite store: bookings, passengers (status + waitlist order), event log |
| `data/`    | Seed JSON: 40 stations, 69 tracks, 25 trains, fare rules, 3,000 bookings, demo scenarios |
| `scripts/` | `generate_seed.py` (seed 42; `--bookings` also writes bookings + demo scenarios), `bench.py`, `cli.py` |
| `docs/`    | [Demo day script and checklist](docs/demo_day.md), [complexity table](docs/complexity_table.md), [benchmarks](docs/benchmarks.md) |
| `tests/`   | pytest + hypothesis                                           |
| `web/`     | React 18 + Vite + TypeScript UI (D3, Recharts, Framer Motion); structure panels inside each screen |

## Run

The data structures are C, so a C compiler (gcc or clang) must be installed. The first import of
`core` compiles `core/c/*.c` into `core/c/build/`, and again whenever a C file changes.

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

Bookings live in SQLite at `data/railfix.db` (created on first start from
`data/bookings_seed.json`; `RAILFIX_DB=/other/path.db` to move it, `RAILFIX_DB=off` for memory only).
At start-up every structure is rebuilt from the database (about 0.3 s); each booking, cancellation,
promotion and hold expiry is written back in one transaction. `POST /demo/reset` reseeds it.
The **Database** screen (`/database`) shows the event log, the waitlist from the structures next to
the same rows from the tables, and a memory-vs-disk consistency check. `GET /demo/scenarios`
lists the demo steps with the PNRs to use (the 2A ticket to cancel, the waiting passengers).

## Rules for `core/`

- No `heapq`, `bisect`, `collections`, `sortedcontainers`, `sorted()` or `.sort()`
  (enforced by `tests/core/test_rules.py`).
- Every class has `snapshot()` (JSON for the structure panels) and reports steps to a `Tracer`.
- Every method's time complexity is in the class docstring.

## Progress

The log below is the build history. The lab-focus rebuild later replaced the AVL tree, trie,
B+ tree, Fenwick tree, interval tree, deque, merge sort, indexed priority queue, Dijkstra and
Floyd–Warshall with the lab structures above (see the table).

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
- [x] Edge cases screen (`/edge-cases`): nine failures of a simple booking system, each run on
  the live data next to RailFix's fix: phantom availability (exact availability + berth-change
  plan), last-berth race (holds at review, min-heap expiry), double payment (idempotent
  confirm), blocked waitlist, senior on an upper berth, family split, Tatkal bots, typo search,
  no direct train
- [x] Frontend redesign: light passenger screens and a dark control room in one identity
  (midnight navy, rail blue, pearl, silver, saffron, emerald; Manrope, Inter, JetBrains Mono,
  all bundled for offline use). Home with an interactive rail map and inline trie trail;
  journey cards with fares and exact availability; connecting journeys compared across all three
  objectives with the Dijkstra/BFS trace replayed on the map; coach explorer with the whole
  consist, spatial bay layouts, a per-berth segment timeline (segment reuse), its bit array and
  the class segment tree, and the group backtracking replayed over the berths; booking stepper
  with the session stack, fare expression tree and berth hold; PNR queues that animate
  promotions and explain skips; Tatkal Arena replaying the backend's frames (tokens, deque
  limiter, circular queue, event min-heap, live charts, order fairness); Admin control room
  with each panel's real structure inline. Developer Mode shows or hides those in-screen
  structure panels (the docked DS Inspector was removed). Projector and reduced-motion
  toggles in the top bar.
- [x] Story demo (`/story`, first tab): one family's journey from search to issued ticket in nine
  chapters, each hitting an edge case on the live backend (typo search, phantom availability, Back
  in the form, group split by someone else's unpaid hold, hold expiry, double-click on Pay,
  segment-wise waitlist promotion, PNR lookup and day reports). Each chapter's presenter
  notes say how it is solved. Every step replays the
  story from a clean run (train 20601 on 2027-03-05), so Back/Next/Restart are deterministic.
  Engine: `engine/story.py`; API: `POST /story/{n}`; tests: `tests/engine/test_story.py`.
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
  the same train. Fewest changes = fewest edges (BFS, with the circular-linked-list queue).
  Ride times are typical times;
  connection timings on a specific date are not checked yet.
- Tatkal: race mode picks random winners among everyone who clicked in each 100 ms tick, so
  bots that send 20 requests a second win most seats. Fair mode flags anyone over 4 requests
  per second (sliding-window queue) and gives each person one token in a waiting room
  queue on a circular linked list. About 15% of bots throttle themselves to look human; they get one token each,
  like a person, which is why fair mode still lets ~10% of seats go to bots.
- Platforms: one BST of (start, end) slots per platform. A new train goes on the least busy
  platform with no overlapping slot (floor + range query, O(h + k) per platform).
