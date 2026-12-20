# Demo day

Eight minutes, then Q&A. Keep the DS Inspector open the whole time: every click shows
the structure behind it. All data below comes from `data/demo_scenarios.json` (seed 42),
so it is the same on every laptop after a reset.

## Start-up (before the panel arrives)

```bash
.venv/bin/uvicorn api.main:app --port 8000      # loads 3,000 seeded bookings (~1 s)
cd web && npm run dev                           # http://localhost:5173
curl -X POST localhost:8000/demo/reset          # run again between rehearsals
```

Wi-Fi off. Browser zoom so the Inspector is readable from the back of the room
(about 125% on a 1080p projector). Open the tabs below in order.

## Script

| Time | Screen | Do this | Say this |
| --- | --- | --- | --- |
| 0:00 | Slides | Three IRCTC pain points: hard-to-find stations, seats wasted on part-journeys, Tatkal bots | Each fix is one hand-written data structure |
| 1:00 | Search `/search` | Type `Ben` in From, then clear it and type `Bengalru` | Trie: the highlighted path is the prefix walk; "Did you mean SBC" is a one-edit fuzzy match |
| 1:45 | Results `/results?from=ASR&to=MYS&date=2027-01-15` | Open **Connecting routes**; switch Fastest → Cheapest → Fewest changes | Dijkstra pops the cheapest node from a heap; BFS uses a plain queue and counts trains, not minutes |
| 2:30 | Coach `/coach?train=20601&coach=S3&date=2027-01-15&from=NDLS&to=PUNE` | Click berth 12, **Book S3-12**, book through. Then open `/coach?train=20601&coach=S3&date=2027-01-16&from=PUNE&to=SBC` | Segment tree range query says the segments are free; range update sells them. Berth 12 shows sold up to Pune and free after: one berth, two tickets |
| 3:30 | Coach → **Seat my family together** | Four passengers: Asha 65 F, Ravi 38 M, Meera 35 F, Kiran 9 M | Backtracking call stack tries bays until four seats fit together; the min-heap gives Asha a lower berth |
| 4:15 | Booking `/booking?train=20601&from=NDLS&to=PUNE&date=2027-01-15&class=3A` | Forward two steps, press **Back**, then show the fare breakdown | Back pops the stack. The fare is an expression tree built by shunting-yard from the formula in `fare_rules.json` |
| 5:00 | Tatkal Arena `/tatkal` | 10,000 users + 200 bots, 400 seats. **Start 10:00:00**, then **Skip to end** | Event heap drives the clock. Race: bots take ~61% of seats. Fair: the deque rate limiter flags floods and the circular queue hands out one token per person; bots fall to ~10% |
| 6:15 | PNR `/pnr?pnr=7120115000` | **Cancel whole ticket** | Hash table finds the PNR in O(1). RAC 7120115048 is confirmed; the senior-citizen quota (7120115051, max-heap) goes to RAC ahead of the ladies (…050) and general (…049) waitlists |
| 7:00 | Admin `/admin` | Block ASR–CDG; run bookings for 10–20 Jan; add train 20699 NDLS AGC VGLJ BPL at 07:00; **Compare** at 1000 | DFS finds ASR cut off. B+ tree walks the leaf chain for the date range; Fenwick tree gives revenue per day. AVL height 4 vs BST height 25 for sorted train numbers |
| 7:45 | Complexity `/complexity` | Point at the hash table and AVL charts | Measured times match the Big-O: hash table flat, AVL 1.7× from 1k to 100k, the list scan 100× |

If anything goes wrong mid-demo: `curl -X POST localhost:8000/demo/reset` and reload.
`tests/engine/test_demo_script.py` runs this exact script against the seeded data.

## Likely viva questions

- **Why a segment tree, not an array per segment?** Range update and range max are both
  O(log n) instead of O(n). The berth bit array then picks the real berth, because a count
  below capacity can still be fragmented.
- **Why AVL, not a plain BST?** Train numbers arrive in order; a BST becomes a chain
  (Admin → Compare, or the table in `docs/benchmarks.md`).
- **Why a B+ tree for dates?** Leaf links make a range scan one descent plus a walk; it is
  how database indexes work.
- **How is double booking prevented?** Segment tree check plus berth bits, and a randomised
  test that books and cancels thousands of times and checks every segment of every berth.
- **Dijkstra's complexity here?** O((V + E) log V) with the indexed priority queue.
- **Circular queue full?** New users get a "try again" message; capacity is set from
  expected load.
- **What is a train "run"?** The date the train left its origin. Boarding at Pune on the
  16th can be the same run as boarding at Delhi on the 15th, so both compete for berths.

## Fallbacks

| Problem | Do this |
| --- | --- |
| Laptop or projector fails | Play the backup recording (USB drive and cloud copy) |
| Tatkal slow on the laptop | Lower users to 5,000; the shape of the result is the same |
| A screen errors | Reset (above), reload, continue from the next row |
| A teammate is absent | Everyone rehearses the whole script, not only their part |

## Checklist for the day before

- [ ] `.venv/bin/pytest` passes on the demo laptop
- [ ] Demo runs fully offline (Wi-Fi off), start to finish
- [ ] `POST /demo/reset` restores the starting state
- [ ] Script rehearsed three times, under 8 minutes each
- [ ] Backup recording copied to a USB drive
- [ ] Browser zoom set; Inspector readable from the back
- [ ] Complexity table printed (Complexity screen → **Print table**, or `docs/complexity_table.md`)
- [ ] `python scripts/bench.py` re-run on the demo laptop so the charts show its own numbers
