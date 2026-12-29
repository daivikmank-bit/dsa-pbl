"""BookingService: book, cancel, PNR status, and the step-by-step booking session.

* pnrs:          HashTable PNR -> booking (open addressing, double hashing)
* by_date:       BST keyed (journey date, PNR) for date-range queries (in-order range walk)
* daily_count:   DayTotals array, bookings per journey day
* daily_revenue: DayTotals array, revenue per journey day (refunds are negative)
* sessions:      HashTable session id -> BookingSession (a Stack of steps; Back pops)
* hold_heap:     priority queue (MinHeap) of (expiry, session) for berths held at review
* messages:      MessageCenter: outbox queue -> per-PNR inbox queues (booking, cancel, promotion)

Berths are held when the passenger reaches the review step, before payment, and
released if they go Back or do not pay within HOLD_SECONDS. The earliest expiry is
always at the top of the heap, so expiring holds costs O(log n) each and checking
costs O(1). Confirm is idempotent: paying twice for one session returns the same PNR.

Persistence (optional): with a ``journal`` attached (db.store.Store), every public
method that changes bookings ends by writing the bookings it touched, plus one event
row per book / cancel / promote / skip / hold expiry, in a single transaction. The
structures above are rebuilt from those rows by ``restore`` at start-up.
"""

import datetime as dt
import time

from core.binary_heap import MinHeap, heap_sort
from core.bst import BST
from core.hash_table import HashTable, make_pnr
from core.messaging import MessageCenter
from core.stack import Stack, StackEmpty
from core.tracer import NULL_TRACER, Tracer
from engine.catalog import parse_date
from engine.inspector import payload
from engine.inventory import SeatClash
from engine.layouts import layout
from engine.waitlist import QUOTAS

DAY0 = dt.date(2026, 12, 1)   # first day the per-day totals cover
WINDOW_DAYS = 400
CANCEL_CHARGE = {"SL": 60, "3A": 180, "2A": 200, "1A": 240, "CC": 90}
GENDERS = ("M", "F", "O")
STEP_ORDER = ("train", "passengers", "review")
HOLD_SECONDS = 600
NOTIFY = ("BOOK", "CANCEL", "PROMOTE")   # events that also send the passenger a message


class BookingError(ValueError):
    pass


class DayTotals:
    """One number per journey day in a plain array: update O(1), range_sum O(days)."""

    def __init__(self, n):
        self.n = n
        self.a = [0] * n

    def build(self, values):
        for i in range(self.n):
            self.a[i] = values[i]

    def update(self, i, delta):
        self.a[i] += delta

    def value(self, i):
        return self.a[i]

    def range_sum(self, i, j):
        total = 0
        for k in range(i, j + 1):
            total += self.a[k]
        return total

    def snapshot(self, lo=0, hi=None):
        hi = self.n - 1 if hi is None else hi
        return {"type": "array", "items": [f"{DAY0 + dt.timedelta(days=k):%d %b}: {self.a[k]}"
                                           for k in range(lo, hi + 1) if self.a[k]][:60]}


class BookingSession:
    def __init__(self, sid):
        self.id = sid
        self.steps = Stack(label=lambda s: s["kind"])
        self.hold = None       # berths held at review (released on Back or expiry)
        self.expired = False   # a hold ran out before payment
        self.done = None       # PNR once confirmed (a second confirm returns it)

    def state(self):
        """Fold the stack bottom to top into the current choices."""
        out = {"id": self.id, "step": "train"}
        for s in self.steps.to_list():
            out[s["kind"]] = s["data"]
        n = len(self.steps)
        out["step"] = STEP_ORDER[n] if n < len(STEP_ORDER) else "confirm"
        out["history"] = [s["kind"] for s in self.steps.to_list()]
        out["hold_expired"] = self.expired
        if self.done:
            out["pnr"] = self.done
        return out


class BookingService:
    def __init__(self, catalog, inventory, allocation, fare, waitlist, clock=None):
        self.catalog = catalog
        self.inventory = inventory
        self.allocation = allocation
        self.fare_service = fare
        self.waitlist = waitlist
        self.pnrs = HashTable()
        self.by_date = BST()
        self.daily_count = DayTotals(WINDOW_DAYS)
        self.daily_revenue = DayTotals(WINDOW_DAYS)
        self.messages = MessageCenter()
        self.sessions = HashTable()
        self._pnr_counter = HashTable()
        self._session_counter = 0
        self._created = 0
        self.clock = clock or time.monotonic
        self.hold_heap = MinHeap(key=lambda e: (e["expires"], e["seq"]), label=lambda e: e["sid"])
        self._hold_seq = 0
        self.journal = None        # db.store.Store, or None for in-memory only
        self._dirty = []           # PNRs changed since the last flush
        self._events = []          # (kind, pnr, detail) since the last flush

    # persistence ---------------------------------------------------------------
    def _touch(self, pnr):
        if self.journal is not None and pnr not in self._dirty:
            self._dirty.append(pnr)

    def _log(self, kind, pnr, detail):
        if pnr is not None and kind in NOTIFY:
            self.messages.send(pnr, kind, detail, at=dt.datetime.now().isoformat(timespec="seconds"))
        if self.journal is not None:
            self._events.append((kind, pnr, detail))

    def _flush(self):
        """Deliver queued messages; write every touched booking and the events, in one transaction."""
        self.messages.deliver()
        if self.journal is None or not (self._dirty or self._events):
            return
        rows = [self.db_record(self.pnrs.get(pnr)) for pnr in self._dirty if pnr in self.pnrs]
        events, self._dirty, self._events = self._events, [], []
        self.journal.save(rows, events)

    def db_record(self, b):
        """record() plus the columns the database keeps for queries and ordering."""
        return dict(self.record(b), start_date=b["start_date"], created=b["created"])

    # validation ------------------------------------------------------------
    def _day_index(self, d):
        k = (parse_date(d) - DAY0).days
        if not 0 <= k < WINDOW_DAYS:
            last = DAY0 + dt.timedelta(days=WINDOW_DAYS - 1)
            raise BookingError(f"journey date must be between {DAY0} and {last}")
        return k

    def _check_passengers(self, passengers, cls, quota):
        if not 1 <= len(passengers) <= 6:
            raise BookingError("a booking has 1 to 6 passengers")
        types = []
        for bay in layout(cls).bays:
            for _, t in bay:
                if t not in types:
                    types.append(t)
        clean = []
        for p in passengers:
            name = str(p.get("name", "")).strip()
            age = p.get("age")
            if not name:
                raise BookingError("every passenger needs a name")
            if not isinstance(age, int) or not 1 <= age <= 120:
                raise BookingError(f"{name}: age must be 1-120")
            gender = p.get("gender", "O")
            if gender not in GENDERS:
                raise BookingError(f"{name}: gender must be M, F or O")
            pref = p.get("pref") or None
            if pref is not None and pref not in types:
                raise BookingError(f"{name}: {cls} has no {pref} berths")
            if quota == "SS" and age < 60:
                raise BookingError(f"{name}: senior citizen quota is for ages 60+")
            if quota == "LD" and gender != "F":
                raise BookingError(f"{name}: ladies quota is for women")
            clean.append({"name": name, "age": age, "gender": gender, "pref": pref})
        return clean

    def _new_pnr(self, number, travel_date):
        key = (str(number), travel_date.isoformat())
        n = self._pnr_counter.get(key, 0)
        mmdd = travel_date.strftime("%m%d")
        while True:
            if n > 999:
                raise BookingError("no PNRs left for this train and date")
            pnr = make_pnr(number, mmdd, n)
            n += 1
            if pnr not in self.pnrs:
                self._pnr_counter.put(key, n)
                return pnr

    # book ------------------------------------------------------------------
    def book(self, number, date, from_code, to_code, cls, passengers, quota="GN",
             tatkal=False, together=False, berths=None):
        """Create a booking. Returns (booking view, inspector payloads)."""
        self.expire_holds()
        train = self.catalog.train(number)
        if cls not in train.classes:
            raise BookingError(f"train {number} has no {cls} class")
        if quota not in QUOTAS:
            raise BookingError(f"quota must be one of {QUOTAS}")
        stretch = train.stretch(from_code, to_code)
        if stretch is None:
            raise BookingError(f"train {number} does not run {from_code} -> {to_code}")
        i, j = stretch
        travel_date = parse_date(date)
        start = train.start_date_for(i, travel_date)
        if not train.runs_from_origin_on(start):
            raise BookingError(f"train {number} does not run on {travel_date} from {from_code}")
        day = self._day_index(travel_date)
        people = self._check_passengers(passengers, cls, quota)
        fare = self.fare_service.fare_for_trip(train, cls, i, j, tatkal=tatkal)

        chosen = self._parse_berths(cls, berths) if berths else None
        placed, inspectors = self.allocation.allocate(number, start, cls, i, j, people, together, chosen)
        pnr = self._new_pnr(number, travel_date)
        self._created += 1
        booking = {
            "pnr": pnr, "train": train.number, "train_name": train.name,
            "date": travel_date.isoformat(), "start_date": start.isoformat(),
            "from": from_code, "to": to_code, "i": i, "j": j, "class": cls,
            "quota": quota, "tatkal": bool(tatkal), "created": self._created,
            "dep": train.stops[i]["dep"], "arr": train.stops[j]["arr"],
            "fare": fare, "total_fare": fare["per_passenger"] * len(people),
            "refunded": 0, "passengers": [],
        }
        for k, p in enumerate(people):
            entry_id = f"{pnr}/{k + 1}"
            if placed[k] is not None:
                status = "CNF"
            else:
                status = self.waitlist.add(number, start, cls, {
                    "id": entry_id, "pnr": pnr, "p": k, "i": i, "j": j, "quota": quota,
                    "name": p["name"], "from": from_code, "to": to_code, "passenger": p})
            p = dict(p, id=entry_id, status=status, berth=placed[k])
            p["booked_as"] = self._label(booking, p)
            booking["passengers"].append(p)
        self.pnrs.put(pnr, booking)
        self.by_date.insert((booking["date"], pnr), pnr)
        self.daily_count.update(day, 1)
        self.daily_revenue.update(day, booking["total_fare"])
        self._touch(pnr)
        self._log("BOOK", pnr, f"{train.number} {cls} {from_code}->{to_code} {travel_date}: " +
                  ", ".join(self._label(booking, p) for p in booking["passengers"]))
        self._flush()

        t = Tracer()
        self.pnrs.tracer = t
        self.pnrs.get(pnr)
        self.pnrs.tracer = NULL_TRACER
        inspectors = [self.inventory.inspector(number, start, cls, operation="range_add (+1 per berth)",
                                               complexity="O(log n)")] + inspectors + [
            payload("hash_table", "put(PNR)", "O(1) average", self.pnrs.snapshot(focus_key=pnr), t),
            payload("bst", "insert (date, PNR)", "O(h), h ~ log n", self.by_date.snapshot(max_nodes=63)),
            payload("array", f"revenue[day {day}] += {booking['total_fare']}", "O(1)",
                    self.daily_revenue.snapshot(day, day)),
        ]
        return self.view(booking), inspectors

    @staticmethod
    def _parse_berths(cls, berths):
        """["S3-12", ...] -> [(coach index, berth number), ...]."""
        lay = layout(cls)
        out = []
        for text in berths:
            coach, _, num = str(text).upper().partition("-")
            if not (coach.startswith(lay.prefix) and coach[1:].isdigit() and num.isdigit()):
                raise BookingError(f"berth {text!r} is not a {cls} berth like {lay.prefix}1-12")
            out.append((int(coach[1:]) - 1, int(num)))
        return out

    def _label(self, booking, p):
        if p["status"] == "CNF":
            b = p["berth"]
            return f"CNF {b['coach']}/{b['berth']}/{b['type']}"
        if p["status"] == "CAN":
            return "CAN"
        pos = self.waitlist.position(booking["train"], booking["start_date"], booking["class"], p["id"])
        if pos is None:
            return p["status"]
        return f"{pos[0]} {pos[1]}"

    def view(self, booking):
        out = dict(booking)
        out["passengers"] = []
        for p in booking["passengers"]:
            q = dict(p)
            q["current"] = self._label(booking, p)
            out["passengers"].append(q)
        statuses = [p["status"] for p in booking["passengers"]]
        if all(s == "CAN" for s in statuses):
            out["status"] = "CANCELLED"
        elif all(s in ("CNF", "CAN") for s in statuses):
            out["status"] = "CONFIRMED"
        elif any(s == "CNF" for s in statuses):
            out["status"] = "PARTIAL"
        else:
            out["status"] = "WAITING"
        return out

    # status ------------------------------------------------------------------
    def get(self, pnr):
        b = self.pnrs.get(str(pnr))
        if b is None:
            raise KeyError(f"PNR {pnr} not found")
        return b

    def inbox(self, pnr):
        """The PNR's messages (oldest first) and the messaging queues behind them."""
        self.get(pnr)
        msgs = [dict(m) for m in self.messages.inbox(pnr)]  # copies: show "read" as it was before this view
        unread = self.messages.unread(pnr)
        snap = self.messages.snapshot(pnr)
        self.messages.mark_read(pnr)
        return {"pnr": str(pnr), "messages": msgs, "unread": unread}, [
            payload("circular_queue", f"inbox of {pnr} (bounded queue, oldest dropped first)", "O(1) enqueue/dequeue",
                    snap["inbox"] or {"type": "list", "nodes": [], "head": None, "tail": None}),
            payload("circular_queue", "outbox: messages waiting to be delivered", "O(1) enqueue/dequeue",
                    snap["outbox"])]

    def status(self, pnr):
        t = Tracer()
        self.pnrs.tracer = t
        try:
            b = self.get(pnr)
        finally:
            self.pnrs.tracer = NULL_TRACER
        insp = payload("hash_table", "get(PNR)", "O(1) average", self.pnrs.snapshot(focus_key=str(pnr)), t)
        return self.view(b), insp

    # cancel -------------------------------------------------------------------
    def cancel(self, pnr, passengers=None):
        """Cancel some (1-based numbers) or all passengers; then promote waiters."""
        b = self.get(pnr)
        nums = passengers or [k + 1 for k in range(len(b["passengers"]))]
        number, start, cls = b["train"], b["start_date"], b["class"]
        cancelled, refund = [], 0
        per = b["fare"]["per_passenger"]
        for n in nums:
            if not 1 <= n <= len(b["passengers"]):
                raise BookingError(f"no passenger {n} on PNR {pnr}")
            p = b["passengers"][n - 1]
            if p["status"] == "CAN":
                continue
            if p["status"] == "CNF":
                br = p["berth"]
                self.inventory.release(number, start, cls, b["i"], b["j"], br["coach_index"], br["berth"])
                refund += max(0, per - CANCEL_CHARGE.get(cls, 0))
            else:
                self.waitlist.remove(number, start, cls, p["id"])
                refund += per  # waiting tickets are refunded in full
            p["status"] = "CAN"
            cancelled.append(n)
        if not cancelled:
            raise BookingError(f"nothing left to cancel on PNR {pnr}")
        day = self._day_index(b["date"])
        b["refunded"] += refund
        self.daily_revenue.update(day, -refund)
        if all(p["status"] == "CAN" for p in b["passengers"]):
            self.daily_count.update(day, -1)
        self._touch(pnr)
        self._log("CANCEL", pnr, f"passenger(s) {', '.join(map(str, cancelled))}, refund Rs {refund}")

        events = self._promote(number, start, cls)
        skipped = [k for k in self.waitlist.last_skipped
                   if not any(e["pnr"] == k["pnr"] and e["p"] + 1 == k["passenger"] for e in events)]
        for k in skipped:
            self._log("SKIP", k["pnr"], f"passenger {k['passenger']} stays {k['list']}: {k['reason']}")
        self._flush()
        inspectors = [self.inventory.inspector(number, start, cls, operation="range_add (-1)")]
        inspectors += self.waitlist.inspector(number, start, cls)
        return {"pnr": pnr, "cancelled": cancelled, "refund": refund,
                "skipped": skipped[:12],
                "promoted": [{"pnr": e["pnr"], "passenger": e["p"] + 1, "from": e["from"], "to": e["to"],
                              "berth": e["berth"]} for e in events],
                "booking": self.view(b)}, inspectors

    def _promote(self, number, start, cls):
        """Give freed berths to RAC / waitlisted passengers whose stretch fits."""
        events = self.waitlist.promote(number, start, cls, self._try_seat(number, start, cls))
        for e in events:
            other = self.get(e["pnr"])
            q = other["passengers"][e["p"]]
            q["status"] = e["to"]
            if e["to"] == "CNF":
                q["berth"] = e["berth"]
            self._touch(e["pnr"])
            where = f" {e['berth']['coach']}-{e['berth']['berth']}" if e["berth"] else ""
            self._log("PROMOTE", e["pnr"], f"passenger {e['p'] + 1}: {e['from']} -> {e['to']}{where}")
        return events

    def _try_seat(self, number, start, cls):
        def attempt(entry):
            placed, _ = self.allocation.allocate(number, start, cls, entry["i"], entry["j"],
                                                 [entry["passenger"]])
            return placed[0]
        return attempt

    # seed bookings ------------------------------------------------------------
    def export(self):
        """Every booking in creation order, in the compact form restore() reads."""
        rows = [self.pnrs.get(k) for k in self.pnrs.keys()]
        return [self.record(b) for b in heap_sort(rows, key=lambda b: b["created"])]

    def record(self, b):
        """One booking in the compact saved form. Waiting passengers carry their queue
        order (seq); refunded appears once something was refunded."""
        out = {
            "pnr": b["pnr"], "train": b["train"], "date": b["date"], "from": b["from"], "to": b["to"],
            "class": b["class"], "quota": b["quota"], "tatkal": b["tatkal"], "passengers": [],
        }
        if b["refunded"]:
            out["refunded"] = b["refunded"]
        for p in b["passengers"]:
            q = {"name": p["name"], "age": p["age"], "gender": p["gender"], "pref": p["pref"],
                 "status": p["status"],
                 "berth": [p["berth"]["coach_index"], p["berth"]["berth"]]
                 if p["status"] == "CNF" and p["berth"] else None}
            if p["status"] in ("RAC", "WL"):
                q["seq"] = self.waitlist.seq_of(p["id"])
            out["passengers"].append(q)
        return out

    def restore(self, records):
        """Load bookings saved by export() without re-running allocation.

        Confirmed passengers re-hold their recorded berths (O(segments) each).
        Cancelled passengers stay cancelled. Waiting passengers go back on the list
        their saved status names (RAC or WL), in saved seq order (merge sort,
        O(w log w)), so the RAC queue, quota heap and general queue come back exactly
        as they were, including quota promotions that jumped ahead of earlier arrivals.
        Records without seq (older files) keep their order in the file.
        Per-day totals are summed into the day arrays in O(n). Much faster than replaying book() for 3,000 bookings.
        """
        counts = [0] * WINDOW_DAYS
        revenue = [0] * WINDOW_DAYS
        waiting = []   # (seq, booking, passenger, entry)
        order = 0
        for r in records:
            train = self.catalog.train(r["train"])
            i, j = train.stretch(r["from"], r["to"])
            travel_date = parse_date(r["date"])
            start = train.start_date_for(i, travel_date)
            fare = self.fare_service.fare_for_trip(train, r["class"], i, j, tatkal=r["tatkal"])
            self._created += 1
            pnr = r["pnr"]
            booking = {
                "pnr": pnr, "train": train.number, "train_name": train.name,
                "date": travel_date.isoformat(), "start_date": start.isoformat(),
                "from": r["from"], "to": r["to"], "i": i, "j": j, "class": r["class"],
                "quota": r["quota"], "tatkal": r["tatkal"], "created": self._created,
                "dep": train.stops[i]["dep"], "arr": train.stops[j]["arr"],
                "fare": fare, "total_fare": fare["per_passenger"] * len(r["passengers"]),
                "refunded": r.get("refunded", 0), "passengers": [],
            }
            for k, p in enumerate(r["passengers"]):
                person = {"name": p["name"], "age": p["age"], "gender": p["gender"], "pref": p["pref"]}
                entry_id = f"{pnr}/{k + 1}"
                status, berth = p["status"], None
                if status == "CNF":
                    berth = self.inventory.hold(train.number, start, r["class"], i, j, p["berth"][0], p["berth"][1])
                q = dict(person, id=entry_id, status=status, berth=berth)
                if status in ("RAC", "WL"):
                    order += 1
                    entry = {"id": entry_id, "pnr": pnr, "p": k, "i": i, "j": j, "quota": r["quota"],
                             "name": p["name"], "from": r["from"], "to": r["to"], "passenger": person,
                             "seq": p.get("seq") or order}
                    waiting.append((entry["seq"], booking, q, entry))
                else:
                    q["booked_as"] = self._label(booking, q)
                booking["passengers"].append(q)
            self.pnrs.put(pnr, booking)
            self.by_date.insert((booking["date"], pnr), pnr)
            key = (train.number, booking["date"])
            used = int(pnr[-3:]) + 1
            if self._pnr_counter.get(key, 0) < used:
                self._pnr_counter.put(key, used)
            day = self._day_index(travel_date)
            if not all(q["status"] == "CAN" for q in booking["passengers"]):
                counts[day] += 1
            revenue[day] += booking["total_fare"] - booking["refunded"]
        for _, booking, q, entry in heap_sort(waiting, key=lambda w: w[0]):
            self.waitlist.put_back(booking["train"], booking["start_date"], booking["class"], entry, q["status"])
        for _, booking, q, _ in waiting:
            q["booked_as"] = self._label(booking, q)
        self.daily_count.build(counts)
        self.daily_revenue.build(revenue)
        return len(records)

    # date range / reports ---------------------------------------------------
    def bookings_between(self, d1, d2):
        t = Tracer()
        self.by_date.tracer = t
        rows = self.by_date.range_query((parse_date(d1).isoformat(),), (parse_date(d2).isoformat(), "~"))
        self.by_date.tracer = NULL_TRACER
        out = [self.view(self.get(pnr)) for _, pnr in rows]
        return out, payload("bst", "range (date, PNR) in-order walk", "O(h + k)", self.by_date.snapshot(max_nodes=63), t)

    # sessions (booking flow with Back) ---------------------------------------
    def start_session(self):
        self.expire_holds()
        self._session_counter += 1
        sid = f"S{self._session_counter:05d}"
        self.sessions.put(sid, BookingSession(sid))
        return self.session(sid)

    def _session(self, sid):
        s = self.sessions.get(sid)
        if s is None:
            raise KeyError(f"session {sid} not found")
        return s

    def session(self, sid):
        self.expire_holds()
        s = self._session(sid)
        return s.state(), payload("stack", "booking flow", "O(1) push/pop", s.steps.snapshot())

    def push_step(self, sid, kind, data):
        self.expire_holds()
        s = self._session(sid)
        if s.done:
            raise BookingError(f"this booking is already confirmed as PNR {s.done}")
        expected = STEP_ORDER[len(s.steps)] if len(s.steps) < len(STEP_ORDER) else None
        if kind != expected:
            raise BookingError(f"next step is {expected!r}, not {kind!r}")
        extra = []
        if kind == "train":
            train = self.catalog.train(data["train"])
            if train.stretch(data["from"], data["to"]) is None or data["class"] not in train.classes:
                raise BookingError("train does not serve that stretch or class")
            parse_date(data["date"])
        elif kind == "passengers":
            st = s.state()["train"]
            data = dict(data)
            data["passengers"] = self._check_passengers(data.get("passengers", []), st["class"],
                                                        data.get("quota", "GN"))
            data["seat_preview"] = self._preview(st, data)
        elif kind == "review":
            data = {"fare": self.session_fare(sid)[0], "hold": self._hold(s)}
            extra.append(self.hold_inspector(f"push hold for {sid}"))
        t = Tracer()
        s.steps.tracer = t
        s.steps.push({"kind": kind, "data": data})
        s.steps.tracer = NULL_TRACER
        insp = payload("stack", f"push {kind}", "O(1)", s.steps.snapshot(), t)
        return s.state(), ([insp] + extra if extra else insp)

    def back(self, sid):
        self.expire_holds()
        s = self._session(sid)
        if s.done:
            raise BookingError(f"this booking is already confirmed as PNR {s.done}")
        t = Tracer()
        s.steps.tracer = t
        try:
            top = s.steps.pop()
        except StackEmpty:
            raise BookingError("already at the first step")
        finally:
            s.steps.tracer = NULL_TRACER
        if top["kind"] == "review":
            self._release_hold(s)
            self._flush()
        return s.state(), payload("stack", "pop (Back)", "O(1)", s.steps.snapshot(), t)

    # holds -------------------------------------------------------------------
    def _allocate(self, tr, ps):
        """Pick and hold berths for the passengers (memory only). Returns (train, start, i, j, placed)."""
        train = self.catalog.train(tr["train"])
        i, j = train.stretch(tr["from"], tr["to"])
        start = train.start_date_for(i, parse_date(tr["date"]))
        chosen = self._parse_berths(tr["class"], ps["berths"]) if ps.get("berths") else None
        placed, _ = self.allocation.allocate(train.number, start, tr["class"], i, j, ps["passengers"],
                                             bool(ps.get("together")), chosen)
        return train, start, i, j, placed

    def _preview(self, tr, ps):
        """Dry run at the passengers step: the berths the hold would take right now, released at once.

        Safe because the API serves one request at a time; allocation is deterministic, so the
        hold at the review step takes the same berths unless someone books in between.
        """
        try:
            train, start, i, j, placed = self._allocate(tr, ps)
        except SeatClash as e:          # e.g. a berth picked on the coach screen was just taken
            return {"held": [], "waiting": len(ps["passengers"]), "error": str(e)}
        for b in placed:
            if b is not None:
                self.inventory.release(train.number, start, tr["class"], i, j, b["coach_index"], b["berth"])
        return self._seat_view(tr["class"], placed, ps)

    def _seat_view(self, cls, berths, ps):
        got = [b for b in berths if b is not None]
        view = {"held": [f"{b['coach']}-{b['berth']} {b['type']}" for b in got], "waiting": len(berths) - len(got),
                # one entry per passenger, in order, for the coach diagram (None = would be waitlisted)
                "seats": [None if b is None else {"coach": b["coach"], "berth": b["berth"], "type": b["type"]}
                          for b in berths]}
        if ps.get("together") and len(berths) > 1:
            # told before payment: did the group get one bay, or will it be split?
            lay = layout(cls)
            bays = len({(b["coach_index"], lay.bay_of(b["berth"])) for b in got})
            view["together"] = {"bays": bays, "same_bay": bays == 1 and not view["waiting"]}
        return view

    def _hold(self, s):
        """Seat the passengers now, before payment; the berths are theirs for HOLD_SECONDS."""
        st = s.state()
        tr, ps = st["train"], st["passengers"]
        train, start, i, j, placed = self._allocate(tr, ps)
        s.expired = False
        if all(b is None for b in placed):     # nothing to hold: they will be waitlisted, not charged yet
            s.hold = None
            return {"held": [], "waiting": len(placed), "seconds_left": 0}
        self._hold_seq += 1
        expires = self.clock() + HOLD_SECONDS
        s.hold = {"number": train.number, "start": start.isoformat(), "class": tr["class"], "i": i, "j": j,
                  "berths": placed, "seq": self._hold_seq, "expires": expires}
        self.hold_heap.push({"sid": s.id, "seq": self._hold_seq, "expires": expires})
        return self.hold_view(s)

    def hold_view(self, s):
        h = s.hold
        if h is None:
            return None
        view = self._seat_view(h["class"], h["berths"], s.state().get("passengers") or {})
        view["seconds_left"] = max(0, round(h["expires"] - self.clock()))
        return view

    def _release_hold(self, s, promote=True):
        h = s.hold
        if h is None:
            return []
        for b in h["berths"]:
            if b is not None:
                self.inventory.release(h["number"], h["start"], h["class"], h["i"], h["j"],
                                       b["coach_index"], b["berth"])
        s.hold = None
        return self._promote(h["number"], h["start"], h["class"]) if promote else []

    def expire_holds(self, now=None, only=None):
        """Release every hold whose time is up. O(log n) per expired hold, O(1) if none.

        Heap entries for holds already released (Back, confirm, end_session) are skipped
        when they reach the top: the session's current hold no longer has that sequence number.

        ``only`` (a set of session ids) limits expiry to those sessions. The story and
        edge-case screens pass a future ``now`` to fast-forward their own holds; any other
        live hold popped on the way is pushed back, so nobody else's hold is touched.
        """
        now = self.clock() if now is None else now
        out, keep = [], []
        while not self.hold_heap.is_empty() and self.hold_heap.peek()["expires"] <= now:
            e = self.hold_heap.pop()
            s = self.sessions.get(e["sid"])
            if s is None or s.hold is None or s.hold["seq"] != e["seq"]:
                continue
            if only is not None and s.id not in only:
                keep.append(e)
                continue
            held = [f"{b['coach']}-{b['berth']}" for b in s.hold["berths"] if b is not None]
            self._log("HOLD_EXPIRED", None, f"session {s.id} did not pay; released {', '.join(held)}")
            promoted = self._release_hold(s)
            s.expired = True
            out.append({"session": s.id, "promoted": promoted})
        for e in keep:
            self.hold_heap.push(e)
        self._flush()
        return out

    def end_session(self, sid):
        """Release a session's hold (if any), take its entries off the hold heap and drop it.

        O(n) heap scan + O(log n) per removal: unlike Back (lazy deletion), a dropped session
        should leave nothing behind for the inspector to show. Used by the story replays.
        """
        s = self.sessions.get(sid)
        if s is None:
            return False
        self._release_hold(s)
        while (k := self.hold_heap.index_where(lambda e: e["sid"] == sid)) >= 0:
            self.hold_heap.remove_at(k)
        self.sessions.delete(sid)
        self._flush()
        return True

    def hold_inspector(self, operation="hold expiry"):
        return payload("min_heap", operation, "O(log n) push/pop, O(1) peek", self.hold_heap.snapshot())

    def session_fare(self, sid):
        st = self._session(sid).state()
        if "train" not in st or "passengers" not in st:
            raise BookingError("choose a train and passengers first")
        tr = st["train"]
        train = self.catalog.train(tr["train"])
        i, j = train.stretch(tr["from"], tr["to"])
        tatkal = bool(st["passengers"].get("tatkal"))
        fare = self.fare_service.fare_for_trip(train, tr["class"], i, j, tatkal=tatkal)
        n = len(st["passengers"]["passengers"])
        fare = dict(fare, passengers=n, total=fare["per_passenger"] * n)
        insp = self.fare_service.inspector(tr["class"], fare["km"], tatkal=tatkal,
                                           superfast=train.type in ("Superfast", "Rajdhani", "Shatabdi"))
        return fare, insp

    def confirm(self, sid):
        """Pay and book. Uses the berths held at review; a second call returns the same PNR."""
        self.expire_holds()
        s = self._session(sid)
        if s.done:
            t = Tracer()
            self.pnrs.tracer = t
            b = self.get(s.done)
            self.pnrs.tracer = NULL_TRACER
            view = dict(self.view(b), duplicate=True)
            return view, [payload("hash_table", "get(PNR): already paid", "O(1) average",
                                  self.pnrs.snapshot(focus_key=s.done), t)]
        st = s.state()
        if "train" not in st or "passengers" not in st:
            raise BookingError("choose a train and passengers first")
        tr, ps = st["train"], st["passengers"]
        berths = ps.get("berths") or None
        held = s.hold
        if held is not None:
            # swap the hold for the booking in one step: release, then book those berths
            all_held = all(b is not None for b in held["berths"])
            self._release_hold(s, promote=False)
            if all_held:
                berths = [f"{b['coach']}-{b['berth']}" for b in held["berths"]]
        view, inspectors = self.book(tr["train"], tr["date"], tr["from"], tr["to"], tr["class"], ps["passengers"],
                                     quota=ps.get("quota", "GN"), tatkal=bool(ps.get("tatkal")),
                                     together=bool(ps.get("together")), berths=berths)
        s.done = view["pnr"]
        view = dict(view, duplicate=False, used_hold=held is not None, hold_expired=s.expired)
        return view, inspectors

    def occupants(self, number, start_date, cls, coach_index):
        """Who holds each berth of one coach on one run: {berth: [{pnr, name, from, to, i, j}]}.

        BST in-order range walk over the run's journey dates (a run spans at most 3 days),
        then a filter on train, run and class. O(log n + k).
        """
        number = str(number)
        start = parse_date(start_date)
        rows = self.by_date.range_query((start.isoformat(),), ((start + dt.timedelta(days=3)).isoformat(), "~"))
        out = {}
        for _, pnr in rows:
            b = self.pnrs.get(pnr)
            if b is None or b["train"] != number or b["start_date"] != start.isoformat() or b["class"] != cls:
                continue
            for p in b["passengers"]:
                br = p["berth"]
                if p["status"] == "CNF" and br is not None and br["coach_index"] == coach_index:
                    out.setdefault(br["berth"], []).append(
                        {"pnr": pnr, "name": p["name"], "age": p["age"], "from": b["from"], "to": b["to"],
                         "i": b["i"], "j": b["j"]})
        return out

    # demo support ---------------------------------------------------------------
    def purge_run(self, number, start_date):
        """Delete every booking, hold and waitlist entry on one train run (for re-running a scenario)."""
        number = str(number)
        start = parse_date(start_date)
        hi = start + dt.timedelta(days=4)
        rows = self.by_date.range_query((start.isoformat(),), (hi.isoformat(), "~"))
        removed, gone = 0, []
        for key, pnr in rows:
            b = self.pnrs.get(pnr)
            if b is None or b["train"] != number or b["start_date"] != start.isoformat():
                continue
            day = self._day_index(b["date"])
            if not all(p["status"] == "CAN" for p in b["passengers"]):
                self.daily_count.update(day, -1)
            self.daily_revenue.update(day, -(b["total_fare"] - b["refunded"]))
            self.pnrs.delete(pnr)
            self.by_date.delete(key)
            gone.append(pnr)
            if (number, b["date"]) in self._pnr_counter:
                self._pnr_counter.delete((number, b["date"]))
            removed += 1
        for sid in self.sessions.keys():
            s = self.sessions.get(sid)
            if s.hold and s.hold["number"] == number and s.hold["start"] == start.isoformat():
                s.hold = None
        train = self.catalog.train(number)
        for cls in train.classes:
            self.inventory.drop(number, start, cls)
            self.waitlist.drop(number, start, cls)
        if self.journal is not None:
            self._dirty = [p for p in self._dirty if p not in gone]
            self.journal.delete(gone, [("PURGE", None, f"demo re-run cleared {removed} bookings on {number} "
                                                        f"run {start.isoformat()}")] if gone else [])
        return removed
