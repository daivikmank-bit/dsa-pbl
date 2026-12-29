"""Edge cases: where a simple reservation system fails, and how RailFix handles them.

Each scenario builds its situation on the live system, on its own run of train
20601 (a February date nobody else uses), so the Coach and PNR screens can show
the result afterwards. Running it again wipes that run first (purge_run).

For every scenario both sides are computed on the same data:
* "simple": a deliberately naive model of the failure (seat counters, first-free
  berth in number order, strict first-in-line waitlist, no hold before payment,
  no repeat-payment check, exact-prefix search, direct trains only). It is a
  model of the behaviour passengers complain about, not anyone's real code.
* "railfix": what the real RailFix services do, with their inspector payloads.
"""

import datetime as dt

from engine.booking import HOLD_SECONDS
from engine.layouts import LOWER_TYPES, layout

TRAIN = "20601"
DAY0 = dt.date(2027, 2, 1)   # scenario k uses the run leaving NDLS on DAY0 + k


def _pax(name, age=30, gender="M", **kw):
    return dict(name=name, age=age, gender=gender, **kw)


def _berth(b):
    return f"{b['coach']}-{b['berth']} {b['type']}"


CASES = [
    {
        "id": "phantom-availability",
        "title": "Shows AVAILABLE, ends up waitlisted after payment",
        "problem": "Seats are counted per segment of the route. Twelve berths are free Delhi→Bhopal and twelve "
                   "others are free Bhopal→Bengaluru, so a seat counter says \"12 available\" for the whole trip. "
                   "No single berth is free end to end: the passenger pays and gets a waitlist ticket.",
        "fix": "The segment tree gives a fast upper bound; the berth bit-array scan confirms it. RailFix shows 0 "
               "whole-trip berths and offers a berth-change plan (greedy interval cover: fewest changes).",
        "structures": ["Segment tree", "Bit array", "Greedy interval cover"],
        "screen": "coach",
    },
    {
        "id": "last-berth-race",
        "title": "Two people pay for the last berth",
        "problem": "One berth left. Two passengers both see \"AVAILABLE 1\", both reach payment and both pay. "
                   "Only one gets the berth; the other's money is stuck until a refund.",
        "fix": "RailFix holds the berth at the review step, before payment. The second passenger is told before "
               "paying. Unpaid holds expire from a min-heap ordered by expiry time and go back to the pool.",
        "structures": ["Min-heap (hold expiry)", "Stack (booking steps)", "Hash table (sessions)"],
        "screen": "booking",
    },
    {
        "id": "double-payment",
        "title": "Double-click on Pay books twice",
        "problem": "The payment page is slow; the passenger clicks Pay again. Two tickets are created and two "
                   "fares charged for one journey.",
        "fix": "Each booking session records its PNR when paid. A second confirm finds the session already paid "
               "and returns the same PNR: one ticket, one charge.",
        "structures": ["Hash table (session → PNR)"],
        "screen": "pnr",
    },
    {
        "id": "waitlist-blocked",
        "title": "A cancelled berth runs empty because the first waiter doesn't fit",
        "problem": "A Delhi→Pune ticket is cancelled. WL 1 wants Delhi→Bengaluru, which the freed berth cannot "
                   "cover. A strict first-in-line waitlist stops there, so WL 2 (Agra→Bhopal) and WL 3 "
                   "(Bhopal→Bhusaval), who both fit, are never confirmed and the berth travels empty.",
        "fix": "Segment-wise promotion: each waiting passenger is tried against the freed segments. WL 1 keeps "
               "their place; WL 2 and WL 3 share the freed berth one after the other.",
        "structures": ["Queue on a circular linked list (waitlist)", "Priority queue: max-heap (quota)", "Segment tree"],
        "screen": "pnr",
    },
    {
        "id": "senior-upper-berth",
        "title": "A 72-year-old is given an upper berth",
        "problem": "Berths are handed out in berth-number order and passenger order. The grandmother is listed "
                   "third, so she gets the third free berth: a side upper, while a lower berth is still free.",
        "fix": "Seniors are seated first, from a min-heap of free lower berths (best fit, then berth number).",
        "structures": ["Min-heap (lower berths)"],
        "screen": "pnr",
    },
    {
        "id": "family-split",
        "title": "A family of four is split across four bays",
        "problem": "The first free berths are one per bay in the first coach, so first-free allocation scatters "
                   "the family (and the 68-year-old gets whatever comes) although a whole bay is free in coach B3.",
        "fix": "\"Seat my family together\": backtracking tries the bays of each coach, pruning as soon as a "
               "placement fails, and picks the tightest fit. The senior still gets a lower berth.",
        "structures": ["Backtracking (call stack)"],
        "screen": "pnr",
    },
    {
        "id": "tatkal-bots",
        "title": "Tatkal at 10:00: bots take most of the seats",
        "problem": "10,000 people and 200 bots click at 10:00:00 for 400 seats. If every request competes, bots "
                   "that fire many requests a second win most seats.",
        "fix": "A sliding window of timestamps (a queue on a circular linked list) flags anyone over 4 requests "
               "a second; a waiting room, also a circular-linked-list queue, gives each person one token, first "
               "come first served; an event priority queue (min-heap) drives the clock.",
        "structures": ["Circular linked list queue (rate limiter)", "Circular linked list queue (waiting room)",
                       "Priority queue: min-heap (events)"],
        "screen": "tatkal",
    },
    {
        "id": "station-typo",
        "title": "One typo and the station can't be found",
        "problem": "Typing \"Bengalru\" (a missing u) matches no station name, so the passenger sees nothing.",
        "fix": "Station names sit in a binary search tree. A prefix is a key range, found by one in-order walk; "
               "when nothing matches, an in-order scan allows one edit and suggests KSR Bengaluru City (SBC).",
        "structures": ["Binary search tree"],
        "screen": "search",
    },
    {
        "id": "no-direct-train",
        "title": "\"No trains found\" when a two-train journey exists",
        "problem": "No train runs Amritsar→Mysuru directly, so a direct-only search shows nothing.",
        "fix": "The ride graph has an edge for every train ride between two stops. Breadth-first search, with "
               "a queue on a circular linked list, finds the connection with the fewest changes.",
        "structures": ["Graph", "BFS", "Circular linked list queue"],
        "screen": "results",
    },
]


class EdgeCaseService:
    def __init__(self, system):
        self.sys = system

    def list(self):
        return [dict(c, date=self._date(k).isoformat() if self._uses_run(c) else None)
                for k, c in enumerate(CASES)]

    @staticmethod
    def _uses_run(case):
        return case["screen"] in ("coach", "booking", "pnr")

    @staticmethod
    def _date(k):
        return DAY0 + dt.timedelta(days=k)

    def run(self, case_id):
        for k, c in enumerate(CASES):
            if c["id"] == case_id:
                date = self._date(k)
                if self._uses_run(c):
                    self.sys.booking.purge_run(TRAIN, date)
                fn = getattr(self, "_" + case_id.replace("-", "_"))
                out = fn(date.isoformat())
                out = dict(c, date=date.isoformat() if self._uses_run(c) else None, **out)
                return out, out.pop("inspector", [])
        raise KeyError(f"no edge case {case_id!r}")

    # helpers -------------------------------------------------------------------
    def _travel_date(self, run_date, frm):
        """The train leaves NDLS on run_date; boarding later stops can be a day or two after."""
        t = self.sys.catalog.train(TRAIN)
        i, _ = t.stretch(frm, t.stops[-1]["code"]) if frm != t.stops[-1]["code"] else (len(t.stops) - 1, 0)
        return (dt.date.fromisoformat(run_date) + dt.timedelta(days=t.dep_day(i))).isoformat()

    def _book(self, run_date, frm, to, cls, people, **kw):
        """Book on the run that leaves NDLS on run_date, whatever the boarding stop."""
        b, insp = self.sys.booking.book(TRAIN, self._travel_date(run_date, frm), frm, to, cls, people, **kw)
        assert b["start_date"] == run_date, (b["start_date"], run_date)
        return b, insp

    def _fill(self, date, cls, berths, frm="NDLS", to="SBC"):
        """Sell exactly these berths (labels like 'H1-3'), six per booking."""
        for k in range(0, len(berths), 6):
            chunk = berths[k:k + 6]
            self._book(date, frm, to, cls, [_pax(f"Booked {k + n + 1}") for n in range(len(chunk))], berths=chunk)

    def _km(self, i, j):
        t = self.sys.catalog.train(TRAIN)
        return t.stops[j]["km"] - t.stops[i]["km"]

    def _session_to_review(self, date, frm, to, cls, people, together=False):
        bk = self.sys.booking
        sid = bk.start_session()[0]["id"]
        bk.push_step(sid, "train", {"train": TRAIN, "from": frm, "to": to,
                                    "date": self._travel_date(date, frm), "class": cls})
        bk.push_step(sid, "passengers", {"passengers": people, "together": together})
        st, _ = bk.push_step(sid, "review", {})
        return sid, st["review"]["hold"]

    # 1 ---------------------------------------------------------------------------
    def _phantom_availability(self, date):
        inv = self.sys.inventory
        self._fill(date, "1A", [f"H1-{b}" for b in range(1, 13)], "NDLS", "BPL")
        self._fill(date, "1A", [f"H1-{b}" for b in range(13, 25)], "BPL", "SBC")
        train = self.sys.catalog.train(TRAIN)
        i, j = train.stretch("NDLS", "SBC")
        st = inv.state(TRAIN, date, "1A")
        # simple: free seats = capacity minus the busiest segment's count
        counter = st.capacity - st.seg.query_max(i, j - 1)
        whole = inv.exact_free_count(TRAIN, date, "1A", i, j)
        from core.tracer import Tracer
        t = Tracer()
        avail = inv.availability(TRAIN, date, "1A", i, j, tracer=t)
        plan = inv.split_plan(TRAIN, date, "1A", i, j)
        codes = [s["code"] for s in train.stops]
        legs = []
        for berth, a, b in plan:
            tk, _ = self._book(date, codes[a], codes[b], "1A", [_pax("Kavya", 41, "F")],
                               berths=[f"{berth['coach']}-{berth['berth']}"])
            legs.append({"pnr": tk["pnr"], "from": codes[a], "to": codes[b], "berth": _berth(berth),
                         "status": tk["status"]})
        change_at = [leg["from"] for leg in legs[1:]]
        return {
            "setup": ["1A on 20601 has one coach, 24 berths.",
                      "H1-1..12 are sold NDLS→BPL; H1-13..24 are sold BPL→SBC.",
                      "Kavya searches NDLS→SBC in 1A."],
            "simple": {"outcome": f"Shows AVAILABLE {counter}. Kavya pays; no berth is free end to end, "
                                  "so the ticket comes out on the waitlist.",
                       "metrics": [["Seats shown", counter], ["Berths really free NDLS→SBC", whole],
                                   ["Paid, then waitlisted", 1 if counter and not whole else 0]]},
            "railfix": {"outcome": f"Shows {avail['status']} (0 whole-trip berths; the segment tree's "
                                   f"{avail['upper_bound']} is only an upper bound). Offers "
                                   f"{len(plan)} berths with a change at {', '.join(change_at)}; "
                                   f"Kavya books both legs, both confirmed.",
                        "metrics": [["Seats shown", avail["available"]], ["Status", avail["status"]],
                                    ["Legs confirmed", sum(1 for l in legs if l["status"] == "CONFIRMED")]],
                        "legs": legs},
            "links": [{"label": "Coach H1, NDLS→SBC", "to": f"/coach?train={TRAIN}&coach=H1&date={date}&from=NDLS&to=SBC"}]
                     + [{"label": f"PNR {l['pnr']}", "to": f"/pnr?pnr={l['pnr']}"} for l in legs],
            "inspector": [inv.inspector(TRAIN, date, "1A", tracer=t, operation="query_max (upper bound)")],
        }

    # 2 ---------------------------------------------------------------------------
    def _last_berth_race(self, date):
        bk = self.sys.booking
        self._fill(date, "1A", [f"H1-{b}" for b in range(1, 24)])
        shown = self.sys.inventory.availability(TRAIN, date, "1A", 0, 9)["status"]
        a, hold_a = self._session_to_review(date, "NDLS", "SBC", "1A", [_pax("Arjun", 34)])
        b, hold_b = self._session_to_review(date, "NDLS", "SBC", "1A", [_pax("Bela", 29, "F")])
        heap_insp = bk.hold_inspector("holds waiting to expire")
        # Arjun closes the tab. Ten minutes pass (simulated: expire as of now + HOLD_SECONDS).
        expired = bk.expire_holds(now=bk.clock() + HOLD_SECONDS + 1, only={a, b})
        bk.back(b)
        st, _ = bk.push_step(b, "review", {})
        hold_b2 = st["review"]["hold"]
        tb, _ = bk.confirm(b)
        return {
            "setup": ["23 of 24 berths in 1A are sold NDLS→SBC; H1-24 is the last one.",
                      f"Search shows {shown}. Arjun and Bela both start booking it."],
            "simple": {"outcome": "Both see AVAILABLE 1 and both pay. One gets H1-24; the other gets a "
                                  "waitlist ticket and waits for a refund.",
                       "metrics": [["Paid", 2], ["Tickets with a berth", 1], ["Refunds pending", 1]]},
            "railfix": {"outcome": f"At review Arjun holds {', '.join(hold_a['held'])} for {HOLD_SECONDS // 60} "
                                   f"minutes. Bela is told before paying that she would be waitlisted. Arjun "
                                   f"leaves; the hold expires from the heap ({len(expired)} released). Bela "
                                   f"reviews again, holds {', '.join(hold_b2['held'])}, pays, and gets "
                                   f"PNR {tb['pnr']} ({tb['status']}).",
                        "metrics": [["Paid", 1], ["Tickets with a berth", 1], ["Refunds pending", 0]],
                        "timeline": [f"Arjun at review: holds {', '.join(hold_a['held']) or 'nothing'}",
                                     f"Bela at review: holds {', '.join(hold_b['held']) or 'nothing'}, "
                                     f"would wait {hold_b['waiting']} (has not paid)",
                                     f"+{HOLD_SECONDS // 60} min, Arjun never paid: {len(expired)} hold expired",
                                     f"Bela at review again: holds {', '.join(hold_b2['held'])}",
                                     f"Bela paid: {tb['pnr']} {tb['status']}"]},
            "links": [{"label": f"PNR {tb['pnr']}", "to": f"/pnr?pnr={tb['pnr']}"},
                      {"label": "Book it yourself (review holds the berth)",
                       "to": f"/booking?train={TRAIN}&from=NDLS&to=SBC&date={date}&class=1A"}],
            "inspector": [heap_insp],
        }

    # 3 ---------------------------------------------------------------------------
    def _double_payment(self, date):
        bk = self.sys.booking
        sid, _ = self._session_to_review(date, "NDLS", "PUNE", "3A", [_pax("Dev", 45)])
        first, insp1 = bk.confirm(sid)
        second, insp2 = bk.confirm(sid)
        rows = bk.bookings_between(date, date)[0]
        mine = [r for r in rows if r["train"] == TRAIN and r["start_date"] == date]
        return {
            "setup": ["Dev books NDLS→PUNE in 3A and clicks Pay twice."],
            "simple": {"outcome": "Each click creates a booking: two PNRs, two fares charged.",
                       "metrics": [["Tickets", 2], ["Charged", f"₹{2 * first['total_fare']:,}"]]},
            "railfix": {"outcome": f"First click: PNR {first['pnr']}. Second click finds the session already "
                                   f"paid and returns the same PNR.",
                        "metrics": [["Tickets", len(mine)], ["Charged", f"₹{first['total_fare']:,}"],
                                    ["Second click", "same PNR" if second["pnr"] == first["pnr"] else "NEW PNR"]]},
            "links": [{"label": f"PNR {first['pnr']}", "to": f"/pnr?pnr={first['pnr']}"}],
            "inspector": insp2,
        }

    # 4 ---------------------------------------------------------------------------
    def _waitlist_blocked(self, date):
        bk = self.sys.booking
        self._fill(date, "1A", [f"H1-{b}" for b in range(1, 24)])
        x, _ = self._book(date, "NDLS", "PUNE", "1A", [_pax("Cancels", 50)], berths=["H1-24"])
        self._book(date, "PUNE", "SBC", "1A", [_pax("Rides on", 31)], berths=["H1-24"])
        w1, _ = self._book(date, "NDLS", "SBC", "1A", [_pax("Nikhil", 40)])
        w2, _ = self._book(date, "AGC", "BPL", "1A", [_pax("Fatima", 36, "F")])
        w3, _ = self._book(date, "BPL", "BSL", "1A", [_pax("Joseph", 58)])
        train = self.sys.catalog.train(TRAIN)
        waiters = [w1, w2, w3]
        freed = (x["i"], x["j"])
        # simple: strict FIFO. Only the head may take the berth; if it doesn't fit, everyone waits.
        head_fits = w1["i"] >= freed[0] and w1["j"] <= freed[1]
        simple_confirmed = 1 if head_fits else 0
        empty_km_simple = 0 if head_fits else self._km(*freed)
        res, insp = bk.cancel(x["pnr"])
        confirmed = [p for p in res["promoted"] if p["to"] == "CNF"]
        used = sum(self._km(w["i"], w["j"]) for w in waiters
                   if any(p["pnr"] == w["pnr"] for p in confirmed))
        names = {w["pnr"]: w["passengers"][0]["name"] for w in waiters}
        w1_now = bk.status(w1["pnr"])[0]["passengers"][0]["current"]
        return {
            "setup": ["1A is full. H1-24 is sold NDLS→PUNE and PUNE→SBC (two tickets).",
                      f"Waitlist: WL 1 {names[w1['pnr']]} NDLS→SBC, WL 2 {names[w2['pnr']]} AGC→BPL, "
                      f"WL 3 {names[w3['pnr']]} BPL→BSL.",
                      f"The NDLS→PUNE ticket ({x['pnr']}) is cancelled."],
            "simple": {"outcome": "WL 1 needs NDLS→SBC, which the freed berth can't cover, so nobody moves. "
                                  f"H1-24 runs empty for {empty_km_simple} km.",
                       "metrics": [["Confirmed from waitlist", simple_confirmed],
                                   ["Berth-km left empty", empty_km_simple]]},
            "railfix": {"outcome": "WL 1 is skipped but keeps their place (" + w1_now + "). " +
                                   " and ".join(f"{names[p['pnr']]} ({p['pnr']})" for p in confirmed) +
                                   f" are confirmed on {', '.join(sorted({_berth(p['berth']) for p in confirmed}))}.",
                        "metrics": [["Confirmed from waitlist", len(confirmed)],
                                    ["Berth-km left empty", self._km(*freed) - used]]},
            "links": [{"label": f"PNR {w['pnr']} ({names[w['pnr']]})", "to": f"/pnr?pnr={w['pnr']}"} for w in waiters]
                     + [{"label": "Coach H1", "to": f"/coach?train={TRAIN}&coach=H1&date={date}&from=NDLS&to=PUNE"}],
            "inspector": insp,
        }

    # 5 ---------------------------------------------------------------------------
    def _senior_upper_berth(self, date):
        lay = layout("2A")
        keep_free = [2, 4, 6, 43]           # UB, UB, SU early; one LB late in the coach
        self._fill(date, "2A", [f"A1-{b}" for b in range(1, lay.berths + 1) if b not in keep_free])
        family = [_pax("Ravi", 35), _pax("Meera", 33, "F"), _pax("Dadi", 72, "F")]
        # simple: passengers in listed order take free berths in number order
        free = [b for b in range(1, lay.berths + 1) if b in keep_free]
        simple = {p["name"]: f"A1-{free[k]} {lay.type_of(free[k])}" for k, p in enumerate(family)}
        b, insp = self._book(date, "NDLS", "SBC", "2A", family)
        got = {p["name"]: _berth(p["berth"]) for p in b["passengers"]}
        dadi_type = b["passengers"][2]["berth"]["type"]
        return {
            "setup": ["2A is nearly full. Free: A1-2 UB, A1-4 UB, A1-6 SU and A1-43 LB.",
                      "Ravi (35), Meera (33) and Dadi (72) book together, Dadi listed last."],
            "simple": {"outcome": f"Dadi gets {simple['Dadi']}: she has to climb, while A1-43 LB is free.",
                       "metrics": [[k, v] for k, v in simple.items()]},
            "railfix": {"outcome": f"Dadi is seated first, from the lower-berth heap: {got['Dadi']}"
                                   + (" (lower)." if dadi_type in LOWER_TYPES else "."),
                        "metrics": [[k, v] for k, v in got.items()]},
            "links": [{"label": f"PNR {b['pnr']}", "to": f"/pnr?pnr={b['pnr']}"}],
            "inspector": [i for i in insp if i["structure"] == "min_heap"] + insp[:1],
        }

    # 6 ---------------------------------------------------------------------------
    def _family_split(self, date):
        lay = layout("3A")
        coaches = self.sys.catalog.train(TRAIN).classes["3A"]
        free = {(0, bay[0][0]) for bay in lay.bays}                       # B1: one berth per bay
        free |= {(coaches - 1, b) for b, _ in lay.bays[5]}                # B3: all of bay 6
        sell = [f"B{c + 1}-{b}" for c in range(coaches) for b in range(1, lay.berths + 1) if (c, b) not in free]
        self._fill(date, "3A", sell)
        family = [_pax("Asha", 68, "F"), _pax("Ravi", 38), _pax("Meera", 35, "F"), _pax("Kiran", 9)]
        order = [(c, b) for c in range(coaches) for b in range(1, lay.berths + 1) if (c, b) in free]
        simple = [(c, b) for c, b in order[:len(family)]]
        simple_bays = len({(c, lay.bay_of(b)) for c, b in simple})
        b, insp = self._book(date, "NDLS", "SBC", "3A", family, together=True)
        got = [p["berth"] for p in b["passengers"]]
        bays = len({(x["coach_index"], lay.bay_of(x["berth"])) for x in got})
        return {
            "setup": ["3A is nearly full. Coach B1 has one free berth in each bay; coach B3 has bay 6 "
                      "(B3-41..48) completely free.",
                      "Asha (68), Ravi, Meera and Kiran (9) book together."],
            "simple": {"outcome": f"First-free gives {', '.join(f'B{c + 1}-{x}' for c, x in simple)}: "
                                  f"{simple_bays} different bays.",
                       "metrics": [["Bays used", simple_bays],
                                   ["Asha's berth", f"B{simple[0][0] + 1}-{simple[0][1]} {lay.type_of(simple[0][1])}"]]},
            "railfix": {"outcome": f"Backtracking seats all four in {bays} bay: "
                                   f"{', '.join(_berth(x) for x in got)}.",
                        "metrics": [["Bays used", bays], ["Asha's berth", _berth(got[0])]]},
            "links": [{"label": f"PNR {b['pnr']}", "to": f"/pnr?pnr={b['pnr']}"},
                      {"label": "Coach B3", "to": f"/coach?train={TRAIN}&coach=B3&date={date}&from=NDLS&to=SBC"}],
            "inspector": [i for i in insp if i["structure"] == "backtracking"],
        }

    # 7 ---------------------------------------------------------------------------
    def _tatkal_bots(self, date):
        sim = self.sys.tatkal
        race, _ = sim.simulate(mode="race")
        fair, insp = sim.simulate(mode="fair")
        pct = lambda r: f"{round(100 * r['bot_share'])}%"   # noqa: E731
        return {
            "setup": ["10,000 people and 200 bots, 400 seats, Tatkal opens at 10:00:00 (seed 42)."],
            "simple": {"outcome": f"Every request competes; bots take {pct(race)} of the seats.",
                       "metrics": [["Bots' share of seats", pct(race)], ["People who got a seat", race["booked_users"]]]},
            "railfix": {"outcome": f"{fair['flagged']} flooding clients are blocked; each person gets one token. "
                                   f"Bots fall to {pct(fair)} (the ones that throttle themselves to look human).",
                        "metrics": [["Bots' share of seats", pct(fair)], ["People who got a seat", fair["booked_users"]]]},
            "links": [{"label": "Watch it in the Tatkal Arena", "to": "/tatkal"}],
            "inspector": insp,
        }

    # 8 ---------------------------------------------------------------------------
    def _station_typo(self, date):
        q = "Bengalru"
        names = [s["name"] for s in self.sys.catalog.station_list]
        plain = [n for n in names if any(w.lower().startswith(q.lower()) for w in n.split())]
        res, insp = self.sys.search.suggest(q)
        found = [f"{s['code']} {s['name']}" for s in res["stations"]]
        return {
            "setup": [f"The passenger types \"{q}\"."],
            "simple": {"outcome": f"Plain prefix match over {len(names)} station names: {len(plain)} results.",
                       "metrics": [["Matches", len(plain)]]},
            "railfix": {"outcome": f"No prefix matches, so the BST scan allows one edit: {', '.join(found)}.",
                        "metrics": [["Matches", len(found)], ["Mode", res["mode"]]]},
            "links": [{"label": "Try it on Search", "to": "/search"}],
            "inspector": [insp],
        }

    # 9 ---------------------------------------------------------------------------
    def _no_direct_train(self, date):
        d = self._date(0).isoformat()
        direct, _ = self.sys.search.direct_trains("ASR", "MYS", d, with_availability=False)
        few, insp = self.sys.search.connecting_routes("ASR", "MYS", "fewest_changes")
        legs = " → ".join(f"{l['train']} {l['from']}→{l['to']}" for l in few["legs"])
        return {
            "setup": ["Amritsar (ASR) to Mysuru (MYS)."],
            "simple": {"outcome": f"Direct trains only: {len(direct)} found. \"No trains found.\"",
                       "metrics": [["Options shown", len(direct)]]},
            "railfix": {"outcome": f"Fewest changes: {legs} ({few['ride_time']}, {few['changes']} change"
                                   f"{'' if few['changes'] == 1 else 's'}).",
                        "metrics": [["Options shown", 1], ["Ride time", few["ride_time"]],
                                    ["Changes", few["changes"]]]},
            "links": [{"label": "See it on Results", "to": f"/results?from=ASR&to=MYS&date={d}"}],
            "inspector": [insp],
        }

