# RailFix: IRCTC booking system DSA project implementation plan

Dec 20, 2026 · Daivik Mankame

## Overview

RailFix is a train booking system modelled on IRCTC. It fixes five well-known booking problems, and every fix is built on a data structure written from scratch. It ships as a web app with a live **DS Inspector** that shows the structure behind each action, so the demo proves the data structures and not just the screens.

**Problems it fixes**

| IRCTC problem | RailFix fix | Core structures |
| --- | --- | --- |
| Tatkal rush feels like a lottery and the site chokes at 10 AM | Virtual waiting room served first come, first served, with bots rate-limited | Circular queue, deque, event min-heap |
| Waitlist and RAC are a black box | Visible waitlist per train and class that moves up automatically on cancellation | Queue, max-heap (quotas) |
| A seat booked for part of the route stays empty for the rest | Segment-wise allocation: one berth is sold for several non-overlapping stretches | Segment tree, bit array |
| Families get split across coaches; seniors miss lower berths | Group seating by backtracking; lower berths go to seniors first | Recursion, min-heap |
| No direct train means no options | Connecting routes ranked by time, fare or fewest changes | Graph, Dijkstra, BFS, DFS |

**Scope**

- In scope: search, routes, seat allocation, booking, cancellation, waitlist, PNR status, the Tatkal simulation, an admin dashboard, and the DS Inspector.
- Out of scope: real payments, real IRCTC data or APIs, user login security, and deployment to the internet. Payment is a mock “Pay” button.

**Assumptions** (change these if they don’t match your course)

- Data structures are written in **C** (`core/c/`), with no library heaps, trees or queues. Thin Python wrappers in `core/` let the rest of the app call them; `heapq`, `bisect`, `collections.deque` and `sortedcontainers` are banned there too.
- A C compiler (gcc or clang) is installed on the demo laptop. The C code compiles itself the first time the app runs.
- Team of 3–4 students, about **6 weeks** to demo day.
- Everything runs offline on one laptop on demo day.

## Architecture and tech stack

RailFix has four layers. Only `core/` holds data structures, so it is the part Sir grades. The structures were first written in Python and then moved to C without changing the engine, API or UI.

```mermaid
flowchart TD
    UI["React frontend (web/)<br/>7 screens + DS Inspector drawer"]
    API["FastAPI routers (api/)<br/>/stations /trains /routes /booking /pnr /tatkal /admin /demo"]
    ENG["Booking engine services (engine/)<br/>Search, Inventory, Allocation, Fare, Booking, Waitlist, Tatkal, Admin"]
    DATA[("Seed JSON (data/)<br/>40 stations, 25 trains")]
    CORE["Hand-written data structures in C (core/c/)<br/>with Python wrappers (core/)<br/>the graded part"]
    UI -->|"REST + JSON: result + inspector snapshot"| API
    API -->|"calls services only"| ENG
    DATA -->|"loaded at startup"| ENG
    ENG -->|"uses"| CORE
```

| Layer | Choice | Why |
| --- | --- | --- |
| Data structures | C, standard library only | Pointers, structs and memory are handled by hand; fast |
| C to Python link | `ctypes` wrappers in `core/*.py`, plus `core/c/item_hooks.c` | The rest of the app uses the structures like normal Python classes |
| Backend | FastAPI + Uvicorn | Small, fast, automatic API docs at `/docs` for the demo |
| Frontend | React 18 + Vite + TypeScript | Fast reloads, typed API calls |
| Visuals | D3 (trees, heaps, graphs), Leaflet (map), Recharts (charts), Framer Motion (animations) | Each fits one job |
| Tests | pytest, hypothesis | Unit, invariant and randomised tests |
| Version control | Git + GitHub, one branch per feature | Clean history to show progress |

**Folder structure**

```
railfix/
├── core/            # Python wrappers + tracer.py (one file per structure)
│   └── c/           # the data structures in C, shared header rf.h
├── engine/          # search, inventory, allocation, fare, booking, waitlist, tatkal, admin
├── api/
│   ├── main.py
│   └── routers/     # stations, trains, routes, booking, pnr, tatkal, admin, demo
├── data/            # seed JSON files
├── scripts/         # generate_seed.py, bench.py
├── tests/           # core/, engine/, api/
├── web/
│   └── src/
│       ├── screens/     # Search, Results, Coach, Booking, TatkalArena, Pnr, Admin
│       ├── inspector/   # ArrayView, ListView, StackView, HeapView, TreeView, GraphView, RecursionView
│       └── api/         # typed client
└── README.md
```

## Data structure modules

The `core/` package holds 27 hand-written structures and algorithms. Each one has a real job in the booking system and an Inspector view.

**Rules every class follows**

1. The C code uses only structs, pointers and arrays it allocates itself. Every structure has a free function, called when its Python wrapper is deleted.
2. Every class has `snapshot()`, which returns a JSON-safe picture of its current state for the DS Inspector.
3. Every mutating method pushes steps to a shared `Tracer` (for example `{"op":"rotate_left","node":12}`), so the UI can replay an operation step by step.
4. Every class has a docstring with the time and space complexity of each method, and a unit test file.

**Linear structures**

| File | Class | Key methods | Time | Used for |
| --- | --- | --- | --- | --- |
| `array2d.py` | `SeatMatrix` | `get(coach, berth)`, `set`, `row(coach)` | O(1) | Coach × berth layout and fare chart |
| `bitarray.py` | `BitArray` | `set_range(i, j)`, `clear_range`, `any_in(i, j)` | O(n/64) | Which route segments a berth is booked for |
| `linked_list.py` | `RouteList` (doubly linked) | `append_stop`, `insert_after`, `remove`, `slice(from, to)` | O(1) insert, O(n) find | A train's stops in order |
| `stack.py` | `Stack` | `push`, `pop`, `peek` | O(1) | Booking-flow back/undo, admin undo, postfix fare evaluation |
| `circular_queue.py` | `CircularQueue` | `enqueue`, `dequeue`, `position_of(token)` | O(1) | Tatkal waiting room (fixed capacity) |
| `queue.py` | `LinkedQueue` | `enqueue`, `dequeue`, `remove(pnr)` | O(1), remove O(n) | General waitlist per train, class and date |
| `deque.py` | `Deque` | `push_back`, `pop_front`, `peek_front` | O(1) | Sliding-window rate limiter |

**Heaps and hashing**

| File | Class | Key methods | Time | Used for |
| --- | --- | --- | --- | --- |
| `binary_heap.py` | `MinHeap`, `MaxHeap` (shared base, key function) | `push`, `pop`, `peek`, `decrease_key`, `heapify` | O(log n), heapify O(n) | Lower berths for seniors, quota waitlists, Dijkstra, simulation event clock |
| `indexed_pq.py` | `IndexedPriorityQueue` | `push`, `pop`, `update(item, key)` | O(log n) | Dijkstra with decrease-key |
| `hash_table.py` | `HashTable` (separate chaining, resizes at load 0.75) | `put`, `get`, `delete`, `load_factor` | O(1) average | PNR lookup, sessions, train-by-code |

**Trees**

| File | Class | Key methods | Time | Used for |
| --- | --- | --- | --- | --- |
| `bst.py` | `BST` | `insert`, `search`, `delete`, `inorder` | O(h) | Baseline to compare against AVL in the demo |
| `avl_tree.py` | `AVLTree` | `insert`, `delete`, `search`, `range(lo, hi)`, rotations | O(log n) | Train-number index |
| `bplus_tree.py` | `BPlusTree` (order 4 for a readable demo) | `insert`, `search`, `range_query(d1, d2)` | O(log n + k) | Bookings by journey date; leaf links for range scans |
| `trie.py` | `Trie` | `insert`, `starts_with(prefix, k)`, `fuzzy(word, max_edits=1)` | O(L) | Station autocomplete by name or code |
| `segment_tree.py` | `SegmentTree` (lazy propagation) | `query_max(l, r)`, `range_add(l, r, v)` | O(log n) | Seat occupancy per route segment (see Booking engine) |
| `fenwick_tree.py` | `FenwickTree` | `update(i, v)`, `prefix_sum(i)`, `range_sum(l, r)` | O(log n) | Admin: bookings and revenue by day |
| `interval_tree.py` | `IntervalTree` (augmented AVL) | `insert(lo, hi, item)`, `overlaps(lo, hi)` | O(log n + k) | Platform allocation at a station |
| `nary_tree.py` | `NaryTree` | `add_child`, `find`, `preorder`, `subtree_count` | O(n) | Zone → division → station hierarchy |
| `expression_tree.py` | `ExpressionTree` | `from_postfix`, `evaluate(env)`, `to_infix` | O(n) | Fare formula (built with the stack) |

**Graphs and algorithms**

| File | Function or class | Time | Used for |
| --- | --- | --- | --- |
| `graph.py` | `Graph` (adjacency list of edges: train, distance, minutes, fare) | — | Station network |
| `graph_algos.py` | `dijkstra(src, dst, weight)` | O((V + E) log V) | Fastest or cheapest route |
| `graph_algos.py` | `bfs_fewest_changes(src, dst)` | O(V + E) | Route with the fewest train changes |
| `graph_algos.py` | `dfs_components(blocked_edges)` (recursive) | O(V + E) | Stations cut off when a track is blocked |
| `graph_algos.py` | `floyd_warshall()` | O(V³), run once at startup | All-pairs distance table for fares |
| `sorting.py` | `merge_sort(items, key)` (recursive), `binary_search(arr, x)` | O(n log n), O(log n) | Sorting results; finding the first train after a time |
| `backtracking.py` | `seat_group(coach_state, n, prefs)` (recursive) | Pruned search | Seating a family together |

## Booking engine

The engine is a set of services in `engine/`. Each service owns its structures, and the API layer only calls services.

**Data model**

| Entity | Fields | Stored in |
| --- | --- | --- |
| Station | code, name, zone, division, lat, lon, platforms | Trie (search), NaryTree (hierarchy), Graph (vertex) |
| Train | number, name, type, route (stops with arrival, departure, km), coaches by class, runs-on days | AVLTree keyed by number, RouteList per train |
| Coach | id (e.g. S3), class (SL, 3A, 2A), berths | SeatMatrix |
| Berth | number, type (LB, MB, UB, SL, SU), segment bits | BitArray per berth per date |
| Booking | PNR, train, date, from, to, class, passengers, fare, status, created\_at | HashTable by PNR, BPlusTree by date |
| Passenger | name, age, gender, quota, berth preference, berth or WL/RAC number | Inside Booking |

PNR format: 10 digits, `<train-number-hash 3><date 4><counter 3>`, generated by the hash table’s own hash function so the demo can show it.

**Services**

| Service | Responsibility | Structures used |
| --- | --- | --- |
| `SearchService` | Station autocomplete; direct trains between two stations on a date; connecting routes | Trie, Graph, Dijkstra, BFS, merge sort, binary search, RouteList |
| `InventoryService` | Seat availability for a stretch of the route | SegmentTree, BitArray, SeatMatrix |
| `AllocationService` | Pick specific berths for passengers | MinHeap (lower berths), backtracking |
| `FareService` | Compute fare from a formula | Stack (infix → postfix), ExpressionTree, Floyd–Warshall table |
| `BookingService` | Run the booking flow, create the PNR, index it | Stack (flow undo), HashTable, BPlusTree, FenwickTree |
| `WaitlistService` | RAC and waitlist; promote on cancellation | LinkedQueue, MaxHeap (quotas) |
| `TatkalSimulator` | Simulate the 10 AM rush | Event MinHeap, CircularQueue, Deque rate limiter |
| `AdminService` | Platforms, zones, track blocks, train index, reports | IntervalTree, NaryTree, DFS, AVLTree, BST, FenwickTree |

**Segment-wise seat allocation (the headline feature)**

1. A train with stations 0 to n−1 has n−1 segments. A journey from station i to station j uses segments i to j−1.
2. For each (train, date, class), a segment tree stores how many berths are booked on each segment. A stretch is available when `query_max(i, j-1) < capacity`. Booking does `range_add(i, j-1, +1)`; cancelling does `range_add(i, j-1, -1)`.
3. To choose the actual berth, each berth keeps a BitArray of booked segments. The service scans berths in the coach and picks the **best fit**: a free berth whose free gap around \[i, j−1\] is smallest. This keeps long free stretches open for longer journeys.
4. Example for the demo: berth S3-12 is booked Delhi → Pune, then sold again Pune → Bengaluru. One berth, two tickets, no overlap.

**Booking flow** (each step is pushed onto the flow stack so Back restores it exactly)

1. Search: pick stations and date.
2. Choose a train and class: availability comes from the segment tree.
3. Passenger details: name, age, gender, quota, berth preference.
4. Fare review: the expression tree evaluates the fare and shows the breakdown.
5. Confirm: allocation runs. Confirmed passengers get berths; the rest go to RAC or the waitlist.
6. Ticket: PNR stored in the hash table, indexed in the B+ tree, and the Fenwick tree updated for that day.

**Cancellation flow**

1. Look up the PNR in the hash table.
2. Free the berth bits and run `range_add(i, j-1, -1)` on the segment tree.
3. Promote from the quota heap first, then from the general queue, for any waiting passenger whose stretch now fits. RAC passengers move to confirmed; waitlisted passengers move to RAC.
4. Update the Fenwick tree (refund as negative revenue) and return the list of promoted PNRs for the UI to animate.

**Allocation rules**

- Seniors (60+), and passengers who ask for a lower berth, take lower berths from the min-heap first, ordered by berth number.
- A group of 2–6 is seated by backtracking: try the same bay first, then neighbouring bays in the same coach, then the same coach anywhere. A branch is pruned as soon as a seat clashes.
- If no full group placement exists, the UI says so and offers to split the group.

## Backend API

FastAPI serves JSON on `localhost:8000`. Every response that changes or reads a structure also returns an `inspector` field: `{ "structure": "segment_tree", "snapshot": {...}, "steps": [...] }`. The UI never computes anything itself; it only draws what the API returns.

| Method | Endpoint | Does | Structures shown in Inspector |
| --- | --- | --- | --- |
| GET | `/stations/suggest?q=ben` | Autocomplete, top 8, with fuzzy fallback | Trie path |
| GET | `/trains/search?from=NDLS&to=SBC&date=2027-01-15&sort=departure` | Direct trains with availability per class | Merge sort, binary search, segment tree |
| GET | `/routes?from&to&mode=fastest\|cheapest\|fewest_changes` | Connecting routes | Dijkstra heap or BFS queue |
| GET | `/trains/{no}/coach/{coach}?date&from&to` | Berth grid with segment bars | SeatMatrix, BitArray |
| POST | `/booking/start` | Opens a booking session | Stack |
| POST | `/booking/{session}/step` | Pushes the next step (train, passengers, fare) | Stack |
| POST | `/booking/{session}/back` | Pops one step | Stack |
| GET | `/booking/{session}/fare` | Fare breakdown | Expression tree |
| POST | `/booking/{session}/confirm` | Allocates berths and creates the PNR | Segment tree, heap, backtracking, hash table, B+ tree, Fenwick |
| GET | `/pnr/{pnr}` | PNR status | Hash table chain |
| POST | `/pnr/{pnr}/cancel` | Cancels and promotes the waitlist | Segment tree, queue, quota heap |
| GET | `/waitlist/{train}/{date}/{class}` | Current RAC and waitlist | Queue, max-heap |
| POST | `/tatkal/simulate` | Runs the rush with `{users, bots, seats, mode: fair\|race, seed}` | Event heap, circular queue, deque |
| GET | `/tatkal/{run_id}/frames?from=&to=` | Simulation frames for playback | — |
| GET | `/admin/bookings?from=2027-01-10&to=2027-01-20` | Bookings in a date range | B+ tree leaf scan |
| GET | `/admin/revenue?from&to` | Bookings and revenue per day | Fenwick tree |
| POST | `/admin/platforms/{station}/assign` | Assign a train to a platform slot, reject clashes | Interval tree |
| GET | `/admin/zones` | Zone → division → station tree | N-ary tree |
| POST | `/admin/block-track` | Block an edge, return cut-off stations | DFS |
| POST | `/admin/trains` | Add a train | AVL rotations (and BST for comparison) |
| POST | `/admin/undo` | Undo the last admin action | Stack |
| POST | `/demo/reset` | Reload seed data with the fixed seed | — |

## Frontend screens and DS Inspector

The UI is React + Vite + TypeScript, with D3 for trees and graphs, Leaflet for the India map, and Recharts for simple charts. It has 7 screens plus the DS Inspector drawer, which is available on every screen.

**Screens**

| # | Screen | What’s on it | What the user does |
| --- | --- | --- | --- |
| 1 | Search | From/To boxes with autocomplete, date picker, India map with the station network | Types “Ben…” and picks a station; sees all stations as dots and tracks as lines |
| 2 | Results | Direct trains list (sort by departure, duration, fare); “Connecting routes” tab with Fastest / Cheapest / Fewest changes | Sorts, switches route mode, sees the route drawn on the map |
| 3 | Coach view | Coach tabs (S1…S8, B1…), berth grid; each berth has a thin bar showing which segments are booked | Hovers a berth to see its bookings; picks berths; “Seat my family together” button |
| 4 | Booking flow | Stepper: Passengers → Fare → Confirm → Ticket; fare breakdown panel | Adds passengers, uses Back, confirms, gets the PNR ticket |
| 5 | Tatkal Rush Arena | Controls (users, bots, seats, seed); two panels side by side, “Random race” and “RailFix fair queue”; live counters and charts | Presses “Start 10:00:00”, watches both modes play out, compares results |
| 6 | PNR and waitlist | PNR search, ticket status, RAC and waitlist columns for a train | Cancels a ticket and watches people move up |
| 7 | Admin | Revenue chart, date-range booking query, platform timeline per station, zone tree, “Block track” on the map, add train | Runs each admin action and undoes it |

**DS Inspector drawer**

The drawer slides in from the right. It shows the structure behind the last action, its complexity, and Step / Play / Reset buttons that replay the `steps` array from the API.

| Renderer | Draws | Used for |
| --- | --- | --- |
| `ArrayView` | Boxes in a row or grid, highlighted cells | SeatMatrix, BitArray, circular queue (as a ring), deque |
| `ListView` | Nodes and arrows | Route linked list, linked queue, hash table chains |
| `StackView` | Vertical stack, top highlighted | Booking flow, admin undo, postfix evaluation |
| `HeapView` | Tree and array side by side, swaps animated | Min-heap, max-heap, event clock |
| `TreeView` (D3) | Binary or n-ary tree, rotations and splits animated | BST, AVL, B+ tree, trie, segment tree, Fenwick, interval tree, expression tree, zone tree |
| `GraphView` (on the map) | Visited nodes, frontier, final path | Dijkstra, BFS, DFS |
| `RecursionView` | Call stack with depth and current choice, backtracks in red | Seat backtracking, merge sort, DFS |

Every renderer also shows a small card: operation name, Big-O for that operation, and the actual count of steps it took (e.g. “AVL insert: O(log n), 4 comparisons, 1 rotation”).

**Tatkal Rush Arena details**

- Simulated users arrive in a burst around 10:00:00 using a fixed seed. Bots send 20–50 requests per second each.
- **Random race** mode: every request competes at once and a random winner is picked per attempt. This approximates today’s experience.
- **Fair queue** mode: the rate limiter drops bot floods, each real user gets one token in the circular queue, and users are served in arrival order.
- Live outputs: queue position for a sample user, seats left, requests rejected, and two charts comparing the modes (wait time distribution and share of bookings won by bots).
- The simulation runs in the backend and returns frames; the UI plays them back, so playback is smooth even with 10,000 users.

## Seed data

All data is synthetic and stored as JSON in `data/`. Real station names and approximate coordinates make the map recognisable; train numbers, timings and fares are made up and labelled “sample data” in the UI footer.

| File | Contents | Size |
| --- | --- | --- |
| `stations.json` | Code, name, zone, division, lat, lon, platform count | 40 stations across 6 zones (e.g. NDLS, CSMT, PUNE, SBC, MAS, HWH, SC, BPL) |
| `tracks.json` | Edges between neighbouring stations: km and typical minutes | About 70 edges |
| `trains.json` | Number, name, class mix, stops with times and km, days of running | 25 trains, 8–20 stops each |
| `fare_rules.json` | Fare formula per class as an infix string, e.g. `base + km * rate * class_mult + tatkal * surcharge + gst` | 5 classes |
| `bookings_seed.json` | Pre-made bookings so coaches aren’t empty on demo day | About 3,000 bookings over 14 days |
| `demo_scenarios.json` | Fixed seed and the exact train, date and berth used in each demo step | One entry per demo-script step |

- A script `scripts/generate_seed.py` builds `trains.json` and `bookings_seed.json` from the station and track files with `random.seed(42)`, so everyone on the team gets identical data.
- `POST /demo/reset` reloads all files and rebuilds every structure in under 2 seconds.
- One demo train (e.g. a Delhi → Bengaluru express via Bhopal and Pune) is hand-written so the segment-reuse demo always uses the same berth.

## Timeline

The core data structures are finished and tested by the end of week 2, so the remaining four weeks go to the engine, the UI and rehearsal. Demo day is assumed to be 1 Feb 2027; move every date by the same amount if yours differs.

```mermaid
gantt
    title RailFix six-week plan (demo date assumed)
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    section Build
    Core data structures   :2026-12-21, 2027-01-03
    Booking engine         :2026-12-28, 2027-01-10
    API layer              :2027-01-04, 2027-01-14
    UI + DS Inspector      :2027-01-04, 2027-01-24
    Tatkal simulator       :2027-01-11, 2027-01-21
    section Finish
    Seed, bench, rehearse  :2027-01-22, 2027-01-28
    Code freeze            :milestone, 2027-01-28, 0d
    Demo day (assumed)     :milestone, 2027-02-01, 0d
```

| Workstream | Start | End |
| --- | --- | --- |
| Core data structures | 21 Dec | 3 Jan |
| Booking engine | 28 Dec | 10 Jan |
| API layer | 4 Jan | 14 Jan |
| UI + DS Inspector | 4 Jan | 24 Jan |
| Tatkal simulator | 11 Jan | 21 Jan |
| Seed, bench, rehearse | 22 Jan | 28 Jan |
| Code freeze | 28 Jan | milestone |
| Demo day (assumed) | 1 Feb | milestone |

**Roles** (for a team of 4; with 3, merge the API and Tatkal roles)

| Role | Owns |
| --- | --- |
| A: Core lead | Linear structures, heaps, hash table, graph algorithms, `bench.py` |
| B: Trees lead | BST, AVL, B+, trie, segment, Fenwick, interval, n-ary and expression trees, invariant tests |
| C: Engine and API | Engine services, FastAPI routers, seed data, Tatkal simulator |
| D: Frontend | Screens, DS Inspector renderers, map, charts |

**Weekly deliverables**

Week 1 (21–27 Dec)

- [ ] Repo, folder structure, `Tracer`, CI running `pytest`
- [ ] Stack, queues, circular queue, deque, linked list, arrays, bit array, hash table, heaps
- [ ] BST, AVL, trie with tests and invariant checks
- [ ] Station and track seed files; React app shell with routing

Week 2 (28 Dec–3 Jan)

- [ ] B+ tree, segment tree, Fenwick, interval, n-ary, expression trees
- [ ] Graph, Dijkstra, BFS, DFS, Floyd–Warshall, merge sort, binary search, backtracking
- [ ] Randomised tests pass for every structure
- [ ] `SearchService` and `InventoryService` started

Week 3 (4–10 Jan)

- [ ] All engine services working from the command line: book, cancel, promote
- [ ] Double-booking randomised test passes
- [ ] API routers for search, coach, booking, PNR
- [ ] Search, Results and Coach screens wired to the API

Week 4 (11–17 Jan)

- [ ] Booking flow and PNR/waitlist screens
- [ ] DS Inspector: ArrayView, StackView, HeapView, TreeView
- [ ] Tatkal simulator backend with fixed seed
- [ ] Admin endpoints

Week 5 (18–24 Jan)

- [ ] Tatkal Rush Arena screen with both modes and charts
- [ ] Admin screen; GraphView and RecursionView
- [ ] `generate_seed.py` and `demo_scenarios.json` final
- [ ] First full run of the demo script

Week 6 (25–31 Jan)

- [ ] Benchmarks and complexity slide
- [ ] Code freeze on 28 Jan; only bug fixes after
- [ ] Rehearse three times; record the backup video
- [ ] Printed complexity table ready

## Testing

Every data structure is tested against a simple, obviously correct version before the UI uses it.

| Level | Tool | What is checked | Target |
| --- | --- | --- | --- |
| Unit | `pytest` | Each method of each `core/` class, including edge cases (empty, one element, duplicates, full circular queue) | Every public method has a test |
| Invariants | `pytest` helper `check_invariants()` per tree | AVL balance and heights, BST order, heap property, B+ tree leaf links and fill, segment tree sums vs leaves | Run after every insert and delete in tests |
| Randomised | `hypothesis` or a seeded loop | 10,000 random operations compared with a naive version: list for heap, sorted list for AVL/B+ tree, brute-force array for segment and Fenwick trees, brute-force path search for Dijkstra on small graphs | Zero mismatches |
| Engine | `pytest` | Book → cancel → promote flows; no berth is ever double-booked on the same segment; waitlist order respected | All demo scenarios pass |
| API | FastAPI `TestClient` | Every endpoint returns the right shape and an `inspector` field | Every endpoint |
| Performance | `scripts/bench.py` | Insert and query times at 1k, 10k, 100k items; results feed the complexity slide | Charts saved for the demo |
| Demo | Manual checklist | The full demo script on the demo laptop, offline, three times in a row | No failures |

- Tests run with `pytest -q` and must pass before anyone merges to `main`.
- The double-booking check is the most important test: after every random sequence of bookings and cancellations, no two bookings may share a berth on the same segment.

## Demo day

The demo runs 8 minutes, then Q&A. Keep the DS Inspector open throughout so every click shows its structure.

**Script**

| Time | Screen | Action | Point to make |
| --- | --- | --- | --- |
| 0:00 | Title slide | Show three IRCTC pain points | Each fix maps to a data structure |
| 1:00 | Search | Type “Ben”, then a typo like “Bengalru” | Trie prefix path; fuzzy match with one edit |
| 1:45 | Results | Switch Fastest → Cheapest → Fewest changes | Dijkstra heap vs BFS queue on the map |
| 2:30 | Coach view | Book Delhi → Pune on S3-12, then Pune → Bengaluru on the same berth | Segment tree query and range update; one berth, two tickets |
| 3:30 | Coach view | “Seat my family together” for 4; book a 65-year-old | Backtracking call stack; min-heap gives the lower berth |
| 4:15 | Booking flow | Go forward two steps, press Back, show fare breakdown | Stack undo; expression tree evaluates the fare |
| 5:00 | Tatkal Arena | Run 10,000 users + 200 bots, both modes | Circular queue, deque rate limiter, event heap; bots win far less in fair mode |
| 6:15 | PNR and waitlist | Cancel a confirmed ticket | Hash table lookup; quota heap then queue promote waiting passengers |
| 7:00 | Admin | Block a track; run a date-range query; add a train | DFS finds cut-off stations; B+ tree leaf scan; AVL rotation vs skewed BST |
| 7:45 | Complexity slide | Benchmark charts from `bench.py` | Measured times match the Big-O claims |

**Likely viva questions to prepare**

- Why a segment tree and not just an array per segment? (O(log n) range query and update vs O(n).)
- Why AVL and not a plain BST? (Show the skewed BST from sorted inserts.)
- Why a B+ tree for dates? (Leaf links make range scans fast; it’s how databases index.)
- How do you guarantee no double booking? (Segment tree check plus berth bits, and the randomised test.)
- What’s the complexity of Dijkstra with your heap? (O((V + E) log V).)
- What happens when the circular queue is full? (New users get a “try again” message; capacity is set from expected load.)

**Risks and fallbacks**

| Risk | Fallback |
| --- | --- |
| Laptop or projector problem | Screen recording of the full demo on a USB drive and in the cloud |
| Simulation too slow on the demo laptop | Pre-computed frames for the fixed seed, loaded from file |
| Map tiles need the internet | Bundle a plain SVG map of India; Leaflet only if online |
| A teammate is absent | Each person rehearses the whole script, not only their part |
| A late bug | Code freeze 3 days before demo day; only bug fixes after that |

**Checklist for the day before**

- [ ] `pytest -q` passes on the demo laptop
- [ ] Demo runs fully offline (Wi-Fi off)
- [ ] `POST /demo/reset` restores the starting state
- [ ] Full script rehearsed three times under 8 minutes
- [ ] Backup recording copied to a USB drive
- [ ] Browser zoom set so the Inspector is readable on the projector
- [ ] One-page complexity table printed for Sir