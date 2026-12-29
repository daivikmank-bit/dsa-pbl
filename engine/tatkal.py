"""TatkalSimulator: the 10:00:00 rush, in two modes, driven by an event min-heap.

Clients
* users: one person each; first click spread after 10:00:00 (exponential, mean 2.5 s)
* bots:  touts; most flood at 20–50 requests/s from 10:00:00.000, and a few
         "smart" bots throttle to about one request per second to look human

Modes
* race (today): every 100 ms tick the server can process `server_rps / 10`
  requests; whoever lands in that tick competes and random winners are picked.
  Losers time out; users retry after 1–4 s (up to 8 tries), bots never stop.
* fair (RailFix): each request passes a per-client sliding-window rate limiter
  (a circular-linked-list queue of timestamps). A client that exceeds 4
  requests/second is flagged as a bot and blocked. An allowed first request
  gets one token in the waiting room (a queue on a circular linked list); the
  server serves tokens first come first served, skipping blocked clients. Serving starts at 10:00:01 so the limiter
  has a full window to spot floods.

Event clock: priority queue (MinHeap) of (time_ms, seq, kind, client). Each event is pushed and
popped once: O(E log E) for E events. Frames are recorded at fixed steps of
simulated time (every 250 ms) so the UI can play the run back smoothly. Each
frame carries real snapshots: the top of the event heap (array slots 0..6), the
front of the waiting room, and the window of the last client the rate limiter
flagged.

Order fairness: among people who got a seat, heap-sort by when they first
clicked and count pairs served out of order (pair count, O(b^2) for b booked
users, at most the number of seats). fairness = 1 - inversions / pairs:
1.0 is strict first come, first served.
"""

import math
import random

from core.binary_heap import MinHeap, heap_sort
from core.circular_queue import CircularLinkedQueue, SlidingWindowLimiter
from core.hash_table import HashTable
from core.tracer import Tracer
from engine.inspector import payload

TICK_MS = 100
FRAME_MS = 250
HORIZON_MS = 180_000
USER_MAX_TRIES = 8
LIMIT_REQS, LIMIT_WINDOW_MS = 4, 1000
FAIR_SERVE_FROM_MS = 1000
SMART_BOT_SHARE = 0.15
WAIT_BINS = [(0, 1000, "<1s"), (1000, 2000, "1–2s"), (2000, 5000, "2–5s"), (5000, 10_000, "5–10s"),
             (10_000, 30_000, "10–30s"), (30_000, None, "30s+")]

REQ, TICK = 1, 0  # ticks sort before requests at the same millisecond


class TatkalSimulator:
    def __init__(self):
        self.runs = HashTable()
        self._count = 0

    def simulate(self, users=10_000, bots=200, seats=400, mode="fair", seed=42, server_rps=50):
        if mode not in ("fair", "race"):
            raise ValueError("mode must be fair or race")
        if not (1 <= users <= 50_000 and 0 <= bots <= 2_000 and 1 <= seats <= 5_000):
            raise ValueError("users 1–50000, bots 0–2000, seats 1–5000")
        if not 10 <= server_rps <= 10_000:
            raise ValueError("server_rps must be 10–10000")
        run = _Run(users, bots, seats, mode, seed, server_rps)
        run.go()
        self._count += 1
        run_id = f"T{self._count:04d}"
        result = run.result()
        result["run_id"] = run_id
        self.runs.put(run_id, {"result": result, "frames": run.frames})
        return result, run.inspectors()

    def frames(self, run_id, lo=0, hi=None):
        r = self.runs.get(run_id)
        if r is None:
            raise KeyError(f"run {run_id} not found")
        frames = r["frames"]
        hi = len(frames) if hi is None else min(hi, len(frames))
        return {"run_id": run_id, "total": len(frames), "from": lo, "frames": frames[lo:hi]}


class _Run:
    def __init__(self, users, bots, seats, mode, seed, server_rps):
        self.users, self.bots, self.seats0, self.mode = users, bots, seats, mode
        self.seed, self.server_rps = seed, server_rps
        self.rnd = random.Random(seed)
        n = users + bots
        self.n = n
        self.is_bot = [k >= users for k in range(n)]
        self.smart = [False] * n
        self.interval = [0] * n          # bot ms between requests
        self.first_req = [-1] * n
        self.tries = [0] * n
        self.done = [False] * n          # booked, gave up, or saw sold out
        self.booked_at = [-1] * n
        self.bot_wins = [0] * n
        self.has_token = [False] * n
        self.blocked = [False] * n
        self.limiters = [None] * n
        self.seats = seats
        self.cap_per_tick = max(1, server_rps * TICK_MS // 1000)
        self.trace = Tracer(max_steps=300)
        self.clock = MinHeap(key=lambda e: (e[0], e[1]), label=_event_label, tracer=self.trace)
        self.queue = CircularLinkedQueue(capacity=n) if mode == "fair" else None
        self.served_tokens = 0           # dequeued so far: where the head is on the ring of n places
        self.queue_trace = Tracer(max_steps=200)
        if self.queue is not None:
            self.queue.tracer = self.queue_trace
        self.bucket = []
        self.seq = 0
        self.stats = {"requests": 0, "rejected": 0, "flagged": 0, "duplicates": 0, "req_users": 0, "req_bots": 0}
        self.frames = []
        self.sold_out_at = None
        self.heap_peak = 0
        self.heap_sample = None
        self.limiter_sample = None
        self.last_flag = None
        self.sample_user = self._pick_sample()

    # set-up ------------------------------------------------------------------
    def _push(self, t, kind, client):
        self.seq += 1
        self.clock.push((t, self.seq, kind, client))

    def _pick_sample(self):
        arrivals = [0] * self.users
        for c in range(self.users):
            arrivals[c] = int(self.rnd.expovariate(1 / 2500))
        self.arrivals = arrivals
        best, gap = 0, None
        for c in range(self.users):
            d = abs(arrivals[c] - 1000)
            if gap is None or d < gap:
                best, gap = c, d
        return best

    def go(self):
        for c in range(self.users):
            self._push(self.arrivals[c], REQ, c)
        for c in range(self.users, self.n):
            smart = self.rnd.random() < SMART_BOT_SHARE
            self.smart[c] = smart
            self.interval[c] = self.rnd.randint(900, 1300) if smart else 1000 // self.rnd.randint(20, 50)
            self._push(self.rnd.randint(0, 50), REQ, c)
        self._push(TICK_MS, TICK, -1)
        next_frame = 0
        # stop clocks only for the first few thousand events
        steps = 0
        while not self.clock.is_empty():
            if len(self.clock) > self.heap_peak:
                self.heap_peak = len(self.clock)
            t, _, kind, c = self.clock.pop()
            steps += 1
            if steps == 400:
                self.clock.tracer = _null()
            if t >= next_frame:
                self._frame(next_frame)
                next_frame += FRAME_MS
                if self.heap_sample is None and t >= 300:
                    self.heap_sample = self.clock.snapshot()
            if t > HORIZON_MS:
                break
            if kind == REQ:
                self._request(c, t)
            else:
                self._tick(t)
            if self._finished():
                break
        self._frame(next_frame)

    def _finished(self):
        if self.seats > 0:
            return False
        if self.mode == "fair":
            return True  # queue members are told "sold out" at once
        return not self.bucket

    # events ----------------------------------------------------------------
    def _request(self, c, t):
        if self.done[c] or self.blocked[c]:
            return
        self.stats["requests"] += 1
        self.stats["req_bots" if self.is_bot[c] else "req_users"] += 1
        if self.first_req[c] < 0:
            self.first_req[c] = t
        bot = self.is_bot[c]
        if self.seats == 0:
            self.done[c] = True
            return
        if bot:
            self._push(t + self.interval[c], REQ, c)
        if self.mode == "race":
            self.bucket.append(c)
            return
        # fair: rate limiter, then one token per client
        lim = self.limiters[c]
        if lim is None:
            lim = SlidingWindowLimiter(LIMIT_REQS, LIMIT_WINDOW_MS)
            self.limiters[c] = lim
        if not lim.allow(t):
            self.blocked[c] = True
            self.stats["flagged"] += 1
            self.stats["rejected"] += 1
            if self.limiter_sample is None:
                self.limiter_sample = {"client": c, "t": t, "window": lim.times.snapshot()}
            self.last_flag = {"client": c, "t": t, "times": lim.times.to_list(), "limit": LIMIT_REQS,
                              "window_ms": LIMIT_WINDOW_MS, "smart": self.smart[c]}
            return
        if self.has_token[c]:
            self.stats["duplicates"] += 1
            return
        if self.queue.try_enqueue(c):
            self.has_token[c] = True
        else:
            self.stats["rejected"] += 1
            self._retry(c, t)

    def _retry(self, c, t):
        if self.is_bot[c]:
            return
        self.tries[c] += 1
        if self.tries[c] >= USER_MAX_TRIES:
            self.done[c] = True
        else:
            self._push(t + self.rnd.randint(1000, 4000), REQ, c)

    def _book(self, c, t):
        self.seats -= 1
        if self.is_bot[c]:
            self.bot_wins[c] += 1
        else:
            self.booked_at[c] = t
            self.done[c] = True
        if self.seats == 0 and self.sold_out_at is None:
            self.sold_out_at = t

    def _tick(self, t):
        if self.mode == "race":
            b = self.bucket
            # Fisher–Yates shuffle: random winners among everyone in this tick
            for k in range(len(b) - 1, 0, -1):
                j = self.rnd.randint(0, k)
                b[k], b[j] = b[j], b[k]
            served = 0
            for c in b:
                if served < self.cap_per_tick and self.seats > 0 and not self.done[c]:
                    served += 1
                    self._book(c, t)
                elif not self.done[c]:
                    self.stats["rejected"] += 1
                    self._retry(c, t)
            self.bucket = []
        elif t >= FAIR_SERVE_FROM_MS:
            served = 0
            while served < self.cap_per_tick and not self.queue.is_empty() and self.seats > 0:
                c = self.queue.dequeue()
                self.served_tokens += 1
                if self.blocked[c]:
                    continue  # flagged after it got a token
                served += 1
                self._book(c, t)
        if self.seats > 0:
            self._push(t + TICK_MS, TICK, -1)

    # output ----------------------------------------------------------------
    def _frame(self, t):
        booked_users = 0
        for c in range(self.users):
            if self.booked_at[c] >= 0:
                booked_users += 1
        bot_total = self.seats0 - self.seats - booked_users
        sample = None
        if self.queue is not None and self.has_token[self.sample_user] and self.booked_at[self.sample_user] < 0:
            p = self.queue.position_of(self.sample_user)
            sample = p + 1 if p >= 0 else None
        self.frames.append({
            "t": t, "seats_left": self.seats, "booked_users": booked_users, "booked_bots": bot_total,
            "queue": len(self.queue) if self.queue is not None else len(self.bucket),
            "requests": self.stats["requests"], "rejected": self.stats["rejected"],
            "req_users": self.stats["req_users"], "req_bots": self.stats["req_bots"],
            "flagged": self.stats["flagged"], "events_pending": len(self.clock),
            "sample_position": sample, "sample_booked": self.booked_at[self.sample_user] >= 0,
            "sample_tries": self.tries[self.sample_user],
            "heap_top": [_event_label(e) for e in self.clock.items()[:7]],
            "ring": self._ring_view(),
            "last_flag": self.last_flag,
        })

    def _ring_view(self, k=12):
        """Front of the waiting room (real ring contents), or None in race mode."""
        if self.queue is None:
            return None
        cap, size = self.queue.capacity, len(self.queue)
        head = self.served_tokens % cap
        tail = (self.served_tokens + size) % cap
        return {"capacity": cap, "head": head, "tail": tail, "size": size,
                "front": [{"client": c, "bot": self.is_bot[c], "slot": (head + m) % self.queue.capacity}
                          for m, c in enumerate(self.queue.front(k))]}

    def result(self):
        waits = []
        for c in range(self.users):
            if self.booked_at[c] >= 0:
                waits.append(self.booked_at[c] - self.first_req[c])
        hist = []
        for lo, hi, label in WAIT_BINS:
            hist.append({"bin": label, "users": sum(1 for w in waits if w >= lo and (hi is None or w < hi))})
        # order fairness: booked people sorted by first click; pairs booked in the other order
        booked = heap_sort([c for c in range(self.users) if self.booked_at[c] >= 0],
                           key=lambda c: (self.first_req[c], c))
        inv = _inversions([self.booked_at[c] for c in booked])
        pairs = len(booked) * (len(booked) - 1) // 2
        fairness = round(1 - inv / pairs, 3) if pairs else 1.0
        mean = round(sum(waits) / len(waits)) if waits else None
        waits = heap_sort(waits)
        sold = self.seats0 - self.seats
        bots_won = 0
        for c in range(self.users, self.n):
            bots_won += self.bot_wins[c]
        sample = self.sample_user
        return {
            "mode": self.mode, "users": self.users, "bots": self.bots, "seats": self.seats0,
            "seed": self.seed, "server_rps": self.server_rps,
            "sold": sold, "sold_out_at_ms": self.sold_out_at,
            "booked_users": len(waits), "booked_bots": bots_won,
            "bot_share": round(bots_won / sold, 3) if sold else 0,
            "smart_bots": sum(1 for c in range(self.users, self.n) if self.smart[c]),
            "requests": self.stats["requests"], "rejected": self.stats["rejected"],
            "flagged": self.stats["flagged"], "duplicates": self.stats["duplicates"],
            "users_gave_up": sum(1 for c in range(self.users) if self.done[c] and self.booked_at[c] < 0
                                 and self.tries[c] >= USER_MAX_TRIES),
            "wait_ms": {"mean": mean, "median": _pct(waits, 50), "p90": _pct(waits, 90),
                        "max": waits[-1] if waits else None},
            "order_fairness": fairness, "out_of_order_pairs": inv,
            "wait_histogram": hist,
            "heap_peak": self.heap_peak,
            "sample_user": {"id": sample, "arrived_ms": self.first_req[sample],
                            "booked_ms": self.booked_at[sample] if self.booked_at[sample] >= 0 else None,
                            "tries": self.tries[sample]},
            "frames": len(self.frames),
        }

    def inspectors(self):
        out = [payload("min_heap", "event clock: pop earliest (time, seq)", "O(log E) per event",
                       _trim_heap(self.heap_sample or self.clock.snapshot()), self.trace,
                       peak_size=self.heap_peak)]
        if self.queue is not None:
            out.append(payload("circular_queue", "waiting room tokens (queue on a circular linked list)",
                               "O(1) enqueue/dequeue", self.queue.snapshot(max_nodes=24), self.queue_trace))
            if self.limiter_sample:
                out.append(payload("circular_queue", f"rate limiter flags client {self.limiter_sample['client']} "
                                            f"at {self.limiter_sample['t']} ms",
                                   "O(1) amortised", self.limiter_sample["window"]))
        return out


def _pct(sorted_vals, p):
    if not sorted_vals:
        return None
    k = max(0, math.ceil(p / 100 * len(sorted_vals)) - 1)
    return sorted_vals[k]


def _event_label(e):
    return f"{e[0]}ms {'tick' if e[2] == TICK else 'req'}{'' if e[2] == TICK else ' #' + str(e[3])}"


def _trim_heap(snap, n=31):
    return dict(snap, array=snap["array"][:n], keys=snap["keys"][:n], truncated=len(snap["array"]) > n)


def _inversions(values):
    """Pairs i < j with values[i] > values[j]. O(n^2); n is at most the seats sold."""
    inv = 0
    for i in range(len(values)):
        vi = values[i]
        for j in range(i + 1, len(values)):
            if vi > values[j]:
                inv += 1
    return inv


def _null():
    from core.tracer import NULL_TRACER
    return NULL_TRACER
