# RailFix: IRCTC booking system DSA project implementation plan

Dec 20, 2026 · Daivik Mankame

## Overview

RailFix is a train booking system modelled on IRCTC. It fixes five well-known booking problems, and every fix is built on a data structure written from scratch. It ships as a web app with a **Developer mode** that shows the structure behind each action inside the screen, so the demo proves the data structures and not just the screens.

**Problems it fixes**

| IRCTC problem | RailFix fix | Core structures |
| --- | --- | --- |
| Tatkal rush feels like a lottery and the site chokes at 10 AM | Virtual waiting room served first come, first served, with bots rate-limited | Queue (circular linked list), event min-heap |
| Waitlist and RAC are a black box | Visible waitlist per train and class that moves up automatically on cancellation | Queue, max-heap (quotas) |
| A seat booked for part of the route stays empty for the rest | Segment-wise allocation: one berth is sold for several non-overlapping stretches | Segment tree, bit array |
| Families get split across coaches; seniors miss lower berths | Group seating by backtracking; lower berths go to seniors first | Recursion, min-heap |
| No direct train means no options | Connecting routes with the fewest train changes | Graph, BFS |

**Scope**

- In scope: search, routes, seat allocation, booking, cancellation, waitlist, PNR status and messages, the Tatkal simulation, an admin dashboard, and Developer mode.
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
    UI["React frontend (web/)<br/>11 screens + Developer mode"]
    API["FastAPI routers (api/)<br/>/stations /trains /routes /booking /pnr /tatkal /admin /demo /story /edge-cases /db /bench"]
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
| Visuals | D3 (trees, heaps, graphs), bundled SVG map, Recharts (charts), Framer Motion (animations) | Each fits one job |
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
│   └── routers/     # stations, trains, routes, booking, pnr, tatkal, admin, demo, story, edge_cases, database, bench
├── db/              # SQLite store
├── data/            # seed JSON files
├── scripts/         # generate_seed.py, bench.py
├── tests/           # core/, engine/, api/
├── web/
│   └── src/
│       ├── screens/     # Home, Results, Coach, Booking, Pnr, EdgeCases, TatkalArena, Admin, Complexity, Database, Story
│       ├── inspector/   # ArrayView, ListView, StackView, HeapView, TreeView, GraphView, RecursionView
│       └── api/         # typed client
└── README.md
```

## Data structure modules

The structures follow the Data Structures lab list (labs 1–3 and 5–10), plus a few supporting ones the booking system needs. Each one has a real job in RailFix. The C code is in `core/c/`; a Python file of the same purpose in `core/` wraps it.

**Rules every class follows**

1. The C code uses only structs, pointers and arrays it allocates itself. Every structure has a free function, called when its Python wrapper is deleted.
2. Every class has `snapshot()`, which returns a JSON-safe picture of its current state for the structure panels.
3. Operations report their steps to a `Tracer` (for example `{"op":"swap","i":0,"j":2}`), so the UI can replay an operation step by step.
4. Every wrapper has a docstring with the time and space complexity of its methods, and the structures are tested in `tests/core/`.

**Lab programmes**

| Lab | C file | Class or function | Key methods | Time | Used for |
| --- | --- | --- | --- | --- | --- |
| 1 | `stack.c`, `expression_tree.c` | `Stack`, `to_postfix` | `push`, `pop`, `peek` | O(1); infix → postfix O(t) | Fare formulas, booking Back, admin undo |
| 2 | `expression_tree.c` | `evaluate_prefix` | scans right to left with an operand stack | O(t) | Checks every fare against the expression tree |
| 3 | `messaging.c` | `MessageCenter` | `send`, `deliver`, `inbox` | O(1) per message | Booking, cancellation and promotion messages |
| 5 | `queue.c` | `CircularLinkedQueue` | `enqueue`, `dequeue`, `remove`, `position_of` | O(1); remove and position O(n) | RAC, general waitlist, Tatkal waiting room and rate limiter, BFS |
| 6 | `hash_table.c` | `HashTable` (open addressing: double hashing or linear probing, resizes at load 0.6) | `put`, `get`, `delete`, `probe_path` | O(1) average | PNR lookup, booking sessions, stop numbers |
| 7 | `binary_heap.c` | `MinHeap`, `MaxHeap`, `heap_sort` | `push`, `pop`, `peek`, `decrease_key`, `heapify` | O(log n); heapify O(n); sort O(n log n) | Lower berths for seniors, quota waitlist, berth holds, Tatkal event clock, all sorting |
| 8 | `expression_tree.c` | `ExpressionTree` | `from_postfix`, `evaluate`, `to_prefix`, `to_infix` | O(t) | Fare formula and its breakdown |
| 9 | `binary_tree.c`, `binary_node.c` | `BinaryTree` (left child, right sibling) | `add_child`, `find`, four traversals, height, leaf count | O(n) | Zone → division → station hierarchy |
| 10 | `bst.c`, `binary_node.c` | `BST` | `insert`, `search`, `delete`, `floor`, `ceiling`, `range`, `prefix`, `build_balanced` | O(h); range O(h + k) | Train index, station search, bookings by date, departures by time, platform slots |

Lab 4 (polynomials) is not used.

**Supporting structures and algorithms**

| C file | Class or function | Key methods | Time | Used for |
| --- | --- | --- | --- | --- |
| `segment_tree.c` | `SegmentTree` (lazy propagation) | `query_max(l, r)`, `range_add(l, r, v)` | O(log n) | Berths booked per route segment (see Booking engine) |
| `bitarray.c` | `BitArray` | `set_range(i, j)`, `clear_range`, `any_in(i, j)` | O(k) for k segments | Which route segments a berth is booked for |
| `array2d.c` | `SeatMatrix` | `get(coach, berth)`, `set`, `row(coach)` | O(1); row O(b) | Coach × berth layout |
| `linked_list.c` | `RouteList` (doubly linked) | `append_stop`, `insert_after`, `remove`, `slice(from, to)` | O(1) insert, O(n) find | A train's stops in order |
| `graph.c` | `Graph` (adjacency lists) | `add_edge`, `neighbours` | O(1); O(degree) | Track network and ride graph (one edge per train ride) |
| `graph.c` | `bfs_fewest_changes(src, dst)` | uses the lab queue | O(V + E) | Route with the fewest train changes |
| `graph.c` | `dfs_components(blocked)` (recursive) | — | O(V + E) | Stations cut off when a track is blocked |
| `backtracking.c` | `seat_group(free, bays, passengers)` (recursive) | — | Pruned search | Seating a family together |

## Booking engine

The engine is a set of services in `engine/`. Each service owns its structures, and the API layer only calls services.

**Data model**

| Entity | Fields | Stored in |
| --- | --- | --- |
| Station | code, name, zone, division, lat, lon, platforms | BST (search), BinaryTree (hierarchy), Graph (vertex) |
| Train | number, name, type, route (stops with arrival, departure, km), coaches by class, runs-on days | BST keyed by number, RouteList per train |
| Coach | id (e.g. S3), class (SL, 3A, 2A, 1A, CC), berths | SeatMatrix |
| Berth | number, type (LB, MB, UB, SL, SU), segment bits | BitArray per berth per date |
| Booking | PNR, train, date, from, to, class, passengers, fare, status, created\_at | HashTable by PNR, BST by (date, PNR), SQLite on disk |
| Passenger | name, age, gender, quota, berth preference, berth or WL/RAC number | Inside Booking |

PNR format: 10 digits, `<train-number-hash 3><date 4><counter 3>`, generated by the hash table’s own hash function so the demo can show it.

**Services**

| Service | Responsibility | Structures used |
| --- | --- | --- |
| `SearchService` | Station autocomplete; direct trains between two stations on a date; connecting routes | BST (key range, ceiling), RouteList, heap sort, Graph, BFS |
| `InventoryService` | Seat availability for a stretch of the route | SegmentTree, BitArray, SeatMatrix |
| `AllocationService` | Pick specific berths for passengers | MinHeap (lower berths), backtracking |
| `FareService` | Compute fare from a formula | Stack (infix → postfix), ExpressionTree, prefix evaluation |
| `BookingService` | Run the booking flow, hold berths, create the PNR, index it, message the passenger | Stack (flow undo), HashTable, BST, MinHeap (hold expiry), MessageCenter, daily totals array |
| `WaitlistService` | RAC and waitlist; promote on cancellation | CircularLinkedQueue, MaxHeap (quotas) |
| `TatkalSimulator` | Simulate the 10 AM rush | Event MinHeap, CircularLinkedQueue (waiting room and rate limiter) |
| `AdminService` | Platforms, zones, track blocks, train index, reports | BST (platform slots, train index), BinaryTree, DFS, Stack (undo), daily totals array |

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
6. Ticket: PNR stored in the hash table, indexed by date in the BST, the daily totals array updated, and a message sent to the passenger.

**Cancellation flow**

1. Look up the PNR in the hash table.
2. Free the berth bits and run `range_add(i, j-1, -1)` on the segment tree.
3. Promote from the quota heap first, then from the general queue, for any waiting passenger whose stretch now fits. RAC passengers move to confirmed; waitlisted passengers move to RAC.
4. Update the daily totals (refund as negative revenue) and return the list of promoted PNRs for the UI to show.

**Allocation rules**

- Seniors (60+), and passengers who ask for a lower berth, take lower berths from the min-heap first: best fit, then coach and berth number.
- A group of 2–6 is seated by backtracking: try the same bay first, then neighbouring bays in the same coach, then the same coach anywhere. A branch is pruned as soon as a seat clashes.
- If no full group placement exists, the UI says so and offers to split the group.

## Backend API

FastAPI serves JSON on `localhost:8000`. Responses that show a structure also return an `inspector` field: `{ "structure": "segment_tree", "snapshot": {...}, "steps": [...] }`. The UI draws what the API returns.

| Method | Endpoint | Does | Structures shown |
| --- | --- | --- | --- |
| GET | `/stations/suggest?q=ben` | Autocomplete, top 8, with fuzzy fallback | BST key range |
| GET | `/trains/search?from=NDLS&to=SBC&date=2027-01-15&sort=departure` | Direct trains with availability per class | Heap sort, BST ceiling, segment tree |
| GET | `/routes?from&to` | Connecting route with the fewest changes | BFS queue |
| GET | `/trains/{no}/coach/{coach}?date&from&to` | Berth grid with segment bars | SeatMatrix, BitArray |
| POST | `/booking/start` | Opens a booking session | Stack |
| POST | `/booking/{session}/step` | Pushes the next step (train, passengers, fare) | Stack |
| POST | `/booking/{session}/back` | Pops one step | Stack |
| GET | `/booking/{session}/fare` | Fare breakdown | Expression tree |
| POST | `/booking/{session}/confirm` | Allocates berths and creates the PNR | Segment tree, heap, backtracking, hash table, BST |
| GET | `/pnr/{pnr}` | PNR status | Hash table probe path |
| GET | `/pnr/{pnr}/messages` | The passenger's messages | Message queues |
| POST | `/pnr/{pnr}/cancel` | Cancels and promotes the waitlist | Segment tree, queue, quota heap |
| GET | `/waitlist/{train}/{date}/{class}` | Current RAC and waitlist | Queue, max-heap |
| POST | `/tatkal/simulate` | Runs the rush with `{users, bots, seats, mode: fair\|race, seed}` | Event heap, waiting-room queue |
| GET | `/tatkal/{run_id}/frames?from=&to=` | Simulation frames for playback | — |
| GET | `/admin/bookings?from=2027-01-10&to=2027-01-20` | Bookings in a date range | BST range |
| GET | `/admin/revenue?from&to` | Bookings and revenue per day | Daily totals array |
| POST | `/admin/platforms/{station}/assign` | Assign a train to a platform slot, reject clashes | BST floor and range |
| GET | `/admin/zones` | Zone → division → station tree | Binary tree |
| POST | `/admin/block-track` | Block an edge, return cut-off stations | DFS |
| POST | `/admin/trains` | Add a train | BST built balanced, next to one built in sorted order |
| GET | `/admin/trees/compare` | Balanced build vs sorted inserts | BST heights |
| POST | `/admin/undo` | Undo the last admin action | Stack |
| POST | `/demo/reset` | Reload seed data with the fixed seed | — |
| POST | `/edge-cases/{case}/run` | Runs one booking failure next to RailFix's fix | Depends on the case |
| POST | `/story/{n}` | Replays the story demo up to chapter n | Depends on the chapter |
| GET | `/db/status`, `/db/consistency` | Database status; checks memory against disk | — |
| GET | `/bench` | Benchmarks and the complexity table | — |

## Frontend screens and Developer mode

The UI is React + Vite + TypeScript, with D3 for trees and graphs, a bundled SVG map of India, and Recharts for simple charts. With Developer mode on, the screens show the structures behind them.

**Screens**

| # | Screen | What’s on it | What the user does |
| --- | --- | --- | --- |
| 1 | Search | From/To boxes with autocomplete, date picker, India map with the station network | Types “Ben…” and picks a station; sees all stations as dots and tracks as lines |
| 2 | Journeys | Direct trains list (sort by departure, duration, fare); connecting route with the fewest changes | Sorts, sees the route drawn on the map |
| 3 | Coaches | Coach tabs (S1…S6, B1…), berth grid; each berth has a thin bar showing which segments are booked | Opens a berth to see its bookings; picks berths; plans seats for a family |
| 4 | Booking | Steps from train to payment; fare breakdown | Adds passengers, uses Back, pays, gets the PNR ticket |
| 5 | PNR | PNR search, ticket status, messages, RAC and waitlist for a train | Cancels a ticket and watches people move up |
| 6 | Edge cases | Nine booking failures: a simple system next to RailFix | Presses “Run it” on each card |
| 7 | Tatkal Arena | Controls (users, bots, seats, seed); “race” and “fair queue” side by side; live counters and charts | Starts the rush, watches both modes, compares results |
| 8 | Control (admin) | Revenue chart, date-range booking query, platform timeline per station, zone tree, track blocking, add train | Runs each admin action and undoes it |
| 9 | Complexity | Complexity table and benchmark charts | Compares measured times with Big-O |
| 10 | Database | What is stored in SQLite, the waitlist, the event log | Cancels a demo ticket; checks memory = disk |
| ★ | Story demo | One family's journey told in chapters | Steps through from search to ticket |

**Developer mode**

It shows the structure behind an action, its complexity, and playback controls that replay the `steps` array from the API.

| Renderer | Draws | Used for |
| --- | --- | --- |
| `ArrayView` | Boxes in a row or grid, highlighted cells | SeatMatrix, BitArray, sorted results |
| `ListView` | Nodes and arrows, hash slots | Route linked list, circular linked queue, hash table and its probe path |
| `StackView` | Vertical stack, top highlighted | Booking flow, admin undo |
| `HeapView` | Tree and array views of a heap | Min-heap, max-heap, event clock |
| `TreeView` (D3) | Binary tree or the station hierarchy | BST, segment tree, expression tree, zone tree |
| `GraphView` | Visited nodes and final path | BFS, DFS |
| `RecursionView` | Steps at their call depth, backtracks in red | Seat backtracking |

Structure cards also show the operation name, its Big-O and the steps it counted (e.g. comparisons and swaps).

**Tatkal Rush Arena details**

- Simulated users arrive in a burst around 10:00:00 using a fixed seed. Bots send 20–50 requests per second each.
- **Random race** mode: every request competes at once and a random winner is picked per attempt. This approximates today’s experience.
- **Fair queue** mode: the rate limiter drops bot floods, each real user gets one place in the waiting-room queue, and users are served in arrival order.
- Live outputs: queue position for a sample user, seats left, requests rejected, and charts comparing the modes.
- The simulation runs in the backend and returns frames; the UI plays them back, so playback is smooth even with 10,000 users.

## Seed data

All data is synthetic and stored as JSON in `data/`. Real station names and approximate coordinates make the map recognisable; train numbers, timings and fares are made up and labelled “sample data” in the UI footer.

| File | Contents | Size |
| --- | --- | --- |
| `stations.json` | Code, name, zone, division, lat, lon, platform count | 40 stations across 6 zones (e.g. NDLS, CSMT, PUNE, SBC, MAS, HWH, SC, BPL) |
| `tracks.json` | Edges between neighbouring stations: km and typical minutes | About 70 edges |
| `trains.json` | Number, name, class mix, stops with times and km, days of running | 25 trains, 8–20 stops each |
| `fare_rules.json` | Fare formula per class as an infix string, e.g. `max(min_fare, round(km * rate)) + reservation + superfast * sf_charge` | 5 classes |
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
    UI + structure panels  :2027-01-04, 2027-01-24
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
| UI + structure panels | 4 Jan | 24 Jan |
| Tatkal simulator | 11 Jan | 21 Jan |
| Seed, bench, rehearse | 22 Jan | 28 Jan |
| Code freeze | 28 Jan | milestone |
| Demo day (assumed) | 1 Feb | milestone |

**Roles** (for a team of 4; with 3, merge the API and Tatkal roles)

| Role | Owns |
| --- | --- |
| A: Core lead | Stack, queue, linked list, arrays, heaps, hash table, messaging, graph algorithms, `bench.py` |
| B: Trees lead | BST, binary tree, segment tree and expression tree, backtracking, invariant tests |
| C: Engine and API | Engine services, FastAPI routers, seed data, Tatkal simulator |
| D: Frontend | Screens, structure renderers, map, charts |

**Weekly deliverables**

Week 1 (21–27 Dec)

- [ ] Repo, folder structure, `Tracer`, CI running `pytest`
- [ ] Stack, circular linked queue, linked list, arrays, bit array, hash table, heaps and heap sort
- [ ] BST and binary tree with tests and invariant checks
- [ ] Station and track seed files; React app shell with routing

Week 2 (28 Dec–3 Jan)

- [ ] Segment tree, expression tree (postfix and prefix), messaging system
- [ ] Graph, BFS, DFS, backtracking
- [ ] Randomised tests pass for every structure
- [ ] `SearchService` and `InventoryService` started

Week 3 (4–10 Jan)

- [ ] All engine services working from the command line: book, cancel, promote
- [ ] Double-booking randomised test passes
- [ ] API routers for search, coach, booking, PNR
- [ ] Search, Results and Coach screens wired to the API

Week 4 (11–17 Jan)

- [ ] Booking flow and PNR/waitlist screens
- [ ] Structure panels: ArrayView, ListView, StackView, HeapView, TreeView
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
| Unit | `pytest` | The methods of the `core/` classes, including edge cases (empty, one element, duplicates, full queue) | All pass |
| Invariants | `pytest` helper `check_invariants()` | BST order, heap property, segment tree sums vs leaves | Run during the random tests |
| Randomised | `hypothesis` or a seeded loop | Thousands of random operations compared with a naive version: list for heap and queue, set for BST, dict for hash table, brute-force array for segment tree and bit array | Zero mismatches |
| Engine | `pytest` | Book → cancel → promote flows; no berth is ever double-booked on the same segment; waitlist order respected | All demo scenarios pass |
| API | FastAPI `TestClient` | Endpoints return the right shape and an `inspector` field where a structure is shown | All pass |
| Performance | `scripts/bench.py` | Insert and query times at 1k, 10k, 100k items; results feed the complexity slide | Charts saved for the demo |
| Demo | Manual checklist | The full demo script on the demo laptop, offline, three times in a row | No failures |

- Tests run with `pytest -q` and must pass before anyone merges to `main`.
- The double-booking check is the most important test: after every random sequence of bookings and cancellations, no two bookings may share a berth on the same segment.

## Demo day

The demo runs 8 minutes, then Q&A. Keep Developer mode on so the screens show their structures. The rehearsed script with exact dates and PNRs is in [docs/demo_day.md](docs/demo_day.md); this is the outline.

**Script**

| Time | Screen | Point to make |
| --- | --- | --- |
| 0:00 | Slides: three IRCTC complaints | Each one is a data-structure problem |
| 0:45 | Edge cases 1–3: false AVAILABLE, last-berth race, double payment | Segment tree and berth bits; min-heap of berth holds; hash table of sessions |
| 3:00 | Edge cases 4–6: empty cancelled berth, senior on an upper berth, split family | Queue and max-heap promotion; min-heap of lower berths; backtracking |
| 5:15 | Edge case 7: Tatkal bots | Sliding-window queue, waiting-room queue, event min-heap |
| 6:15 | Edge cases 8–9: a typo, no direct train | BST prefix range and one-edit scan; BFS for the fewest changes |
| 7:10 | Coaches | One berth, several passengers on different segments |
| 7:40 | Complexity | Measured growth matches the Big-O claims |

**Likely viva questions to prepare**

- Why a segment tree and not just an array per segment? (O(log n) range query and update vs O(n).)
- Train numbers arrive in order, so won't the BST become a chain? (Yes if inserted one by one, so it is built middle key first; show the sorted-insert comparison.)
- How do you search bookings by date? (BST keyed by (date, PNR); a date range is an in-order range query, O(h + k).)
- Why double hashing? (Keys that collide take different steps, so clusters stay short; linear probing is kept to compare.)
- How do you guarantee no double booking? (Segment tree check plus berth bits, and the randomised test.)
- What’s the complexity of BFS here? (O(V + E); each enqueue and dequeue on the circular linked list is O(1).)
- How does C store Python objects? (As `void *` pointers; only `item_hooks.c` knows what they are.)
- What happens when the waiting-room queue is full? (New users get a “try again” message; capacity is set from expected load.)

**Risks and fallbacks**

| Risk | Fallback |
| --- | --- |
| Laptop or projector problem | Screen recording of the full demo on a USB drive and in the cloud |
| Simulation too slow on the demo laptop | Pre-computed frames for the fixed seed, loaded from file |
| No internet at the venue | Nothing to do: the map and fonts are bundled, so everything runs offline |
| A teammate is absent | Each person rehearses the whole script, not only their part |
| A late bug | Code freeze 3 days before demo day; only bug fixes after that |

**Checklist for the day before**

- [ ] `pytest -q` passes on the demo laptop
- [ ] Demo runs fully offline (Wi-Fi off)
- [ ] `POST /demo/reset` restores the starting state
- [ ] Full script rehearsed three times under 8 minutes
- [ ] Backup recording copied to a USB drive
- [ ] Browser zoom set so the structure panels are readable on the projector
- [ ] One-page complexity table printed for Sir