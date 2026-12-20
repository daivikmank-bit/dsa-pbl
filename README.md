# RailFix

An IRCTC-style train booking system where every fix is built on a hand-written
data structure. See [imp_plan.md](imp_plan.md) for the full plan.

## Layout

| Folder     | What                                                          |
| ---------- | ------------------------------------------------------------- |
| `core/`    | Hand-written data structures (the graded part) + `tracer.py`  |
| `engine/`  | Booking services (week 2–3)                                   |
| `api/`     | FastAPI routers (week 3)                                      |
| `data/`    | Seed JSON: 40 stations, 68 tracks                             |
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
- [ ] Week 2: B+ tree, segment tree, Fenwick, interval, n-ary, expression trees; graph
  algorithms; backtracking; SearchService and InventoryService
