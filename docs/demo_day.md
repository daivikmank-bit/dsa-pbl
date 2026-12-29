# Demo day

Eight minutes, then Q&A. Keep **Developer** on so the screens show the structure behind
each step. All data below comes from `data/demo_scenarios.json` (seed 42),
so it is the same on every laptop after a reset.

## Start-up (before the panel arrives)

```bash
.venv/bin/uvicorn api.main:app --port 8000      # loads 3,000 seeded bookings (~1 s)
cd web && npm run dev                           # http://localhost:5173
curl -X POST localhost:8000/demo/reset          # run again between rehearsals
```

Wi-Fi off. Turn on **Projector** in the top bar (larger type, stronger contrast) and keep
**Developer** on so the structure panels show inside each screen. Open the tabs below in order.

## Script: where booking breaks, and the fix

No normal bookings. Every minute shows a failure passengers know, then the structure that
fixes it. Open **Edge cases** (`/edge-cases`, or the departure board at the bottom of the home page), press **Run it** on each card,
and point at the red-topped column (simple system) then the green one (RailFix). Each run builds the
situation on its own run of train 20601 (1–9 Feb), so it can be re-run and the links open the
real Coach and PNR screens. Say once at the start: the red column is a simple model of the
failure run on the same data, not IRCTC's code.

| Time | Card | Show | Say |
| --- | --- | --- | --- |
| 0:00 | Slides | Three complaints: "it said available and I got WL", "I paid twice", "my mother got an upper berth" | Each one is a data-structure problem |
| 0:45 | 1. Shows AVAILABLE, ends up waitlisted | Red: AVAILABLE 12, 0 really free. Blue: BERTH CHANGE, two legs confirmed. Click **Coach H1** | The segment tree is a fast upper bound; the berth bit arrays are the truth. Greedy interval cover gives the fewest berth changes. Results now says BERTH CHANGE, not AVAILABLE |
| 1:45 | 2. Two people pay for the last berth | Timeline: Arjun holds H1-24 at review, Bela is told before paying, the hold expires, Bela gets it | Holds are pushed on a min-heap by expiry time; the top is always the next one to expire, O(1) to check, O(log n) to remove |
| 2:30 | 3. Double-click on Pay | 2 tickets vs 1, same PNR | The session (hash table) remembers its PNR; confirm is idempotent |
| 3:00 | 4. Cancelled berth runs empty | 0 vs 2 confirmed; 1,550 vs 645 berth-km empty. Click **PNR (Nikhil)**: still WL 1 | Segment-wise promotion skips a waiter who doesn't fit without losing their place; queue for general, max-heap for quotas |
| 4:00 | 5. 72-year-old on an upper berth | Dadi: A1-6 SU vs A1-43 LB | Seniors first, from a min-heap of free lower berths |
| 4:30 | 6. Family split across four bays | 4 bays vs 1; open the Coach screen, press **Plan seats** and play the backtracking | Backtracking tries bays coach by coach and prunes on the first clash |
| 5:15 | 7. Tatkal bots | 61% vs 10% bot share. Optional: open the Arena and press Start | Sliding-window queue flags floods; waiting-room queue on a circular linked list; event min-heap clock |
| 6:15 | 8. One typo | 0 matches vs SBC | BST prefix range query, then one-edit fuzzy in-order scan |
| 6:45 | 9. No trains found | 0 options vs a two-change route | Ride graph; BFS (circular-linked-list queue) for fewest changes |
| 7:10 | Coach explorer: open B1 or S1 of 20601 on 15 Jan | A berth with two passengers on its timeline; press **Plan seats** | One berth, many passengers on non-overlapping segments; the bit array and segment tree beside it |
| 7:40 | Complexity `/complexity` | Hash table (double vs linear probing) and BST charts | Measured times match the Big-O claims |

If a card errors, press **Run again**: it wipes that run and rebuilds it. If everything is
odd, `curl -X POST localhost:8000/demo/reset`. `tests/engine/test_edge_cases.py` checks every
number on these cards.

## Add-on: the database and the waiting list (3 min)

Open **Database** (`/database`) beside **PNR**. Reset first. Bookings are stored in SQLite
(`data/railfix.db`); the structures are rebuilt from it at start-up.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | Database screen: 3,000 bookings, loaded from database in about 0.3 s; *Waiting list, twice* for 20601 2A on 15 Jan: Rahul Gupta RAC 1; Arjun (SS), Aditya (LD), Sai (GN) waiting | Each list is one structure: a queue for RAC, a max-heap for quotas, a queue for general. The table on the right holds only status and arrival order (seq) |
| 0:40 | **Cancel demo ticket 7120115000** | One cancellation, one transaction: Rahul is confirmed in A1-5, Arjun (senior citizen) jumps to RAC through the heap. The event log shows CANCEL, PROMOTE ×2 and SKIP ×7 |
| 1:20 | Click a SKIP PNR | The freed berth doesn't cover their trip: skipped, but they keep their place |
| 1:50 | Ctrl-C the API, start it again, reload | The queues and the heap were rebuilt from the tables: Arjun is still RAC 1, 7120115000 stays cancelled |
| 2:30 | **Check memory = disk** | Every booking in memory equals its rows on disk, waitlist order included |

Talking point: SQLite keeps its own indexes on disk; in memory we use our own BST for bookings by date.

## Likely viva questions

- **Why a segment tree, not an array per segment?** Range update and range max are both
  O(log n) instead of O(n). The berth bit array then picks the real berth, because a count
  below capacity can still be fragmented.
- **Train numbers arrive in order: won't the BST become a chain?** Yes if inserted one by
  one, so the index is built middle key first from the sorted list (height ⌈log₂(n+1)⌉).
  Admin → Compare, or the table in `docs/benchmarks.md`.
- **Bookings by date?** BST keyed (date, PNR); a date range is an in-order range query,
  O(h + k).
- **Why double hashing?** The step comes from a second hash, so keys that collide at the
  same slot take different paths and clusters stay short; linear probing is kept to compare.
- **How is double booking prevented?** Segment tree check plus berth bits, and a randomised
  test that books and cancels thousands of times and checks every segment of every berth.
- **BFS complexity here?** O(V + E); each enqueue/dequeue on the circular linked list is O(1).
- **Circular queue full?** New users get a "try again" message; capacity is set from
  expected load.
- **How do you know the berth is really free before payment?** It is held at the review
  step. Holds expire from a min-heap; an expired hold goes to the waitlist first.
- **Why greedy for the berth-change plan?** Taking the berth that stays free furthest each
  time is optimal for interval cover: any plan can be swapped step by step into the greedy
  one without adding a change.
- **Why keep the structures if there is a database?** The database is the durable copy; the
  structures are the working copy that answers search, seating and promotion fast. SQL never
  decides who gets promoted: the tables store status and arrival order, the heap and queues
  give promotion order.
- **What if the server crashes mid-cancellation?** The cancellation, its promotions and skips
  are written in one transaction, so the database never holds a half-moved waitlist.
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
- [ ] Browser zoom set; structure panels readable from the back
- [ ] Complexity table printed (Complexity screen → **Print table**, or `docs/complexity_table.md`)
- [ ] `python scripts/bench.py` re-run on the demo laptop so the charts show its own numbers
