"""Story mode: one passenger journey from search to issued ticket, hitting the edge cases on the way.

The Sharma family (Asha 68, Ravi 38, Meera 35, Kiran 9) travel New Delhi -> KSR Bengaluru
on train 20601. Every chapter runs the real RailFix services on one train run that nobody
else uses (STORY_DATE), and returns three things:

* ``screen``: what the passenger sees (facts, tables, a timeline, the e-ticket)
* ``explain``: what a simple system would do here, and how RailFix solves it, structure by
  structure, with the time complexity of each
* ``inspector``: the real snapshots and traces of those structures, for the DS Inspector

Chapters depend on the ones before them (the hold Rohan places in chapter 0 is what splits the
family in chapter 4), so ``run(k)`` wipes the run and replays chapters 0..k. Every step is
therefore deterministic: Next, Back and Restart always show the same result.
"""

import datetime as dt

from core.tracer import NULL_TRACER, Tracer
from engine.booking import HOLD_SECONDS
from engine.inspector import payload
from engine.layouts import layout

TRAIN = "20601"
STORY_DATE = dt.date(2027, 3, 5)
FROM, TO = "NDLS", "SBC"
FREE_BAY = 5        # 3A: this bay (0-based) of the last coach is left free for the family
ROHAN_GROUP = 5     # ...and Rohan's unpaid group holds this many of its berths
SPLIT_AT = "PUNE"   # 2A: A1-48 is sold in two halves, Vikram's ending here
DAY = f"{STORY_DATE.day} {STORY_DATE:%b}"            # "5 Mar"
LONG_DAY = f"{STORY_DATE.day} {STORY_DATE:%B}"       # "5 March"
REPORT_TO = (STORY_DATE + dt.timedelta(days=3)).isoformat()   # a run's bookings start within 3 days

FAMILY = [
    {"name": "Asha Sharma", "age": 68, "gender": "F", "pref": None},
    {"name": "Ravi Sharma", "age": 38, "gender": "M", "pref": None},
    {"name": "Meera Sharma", "age": 35, "gender": "F", "pref": None},
    {"name": "Kiran Sharma", "age": 9, "gender": "M", "pref": None},
]

CHAPTERS = [
    ("setup", "Tonight's train", f"Garden City Express on {LONG_DAY}: what is already sold"),
    ("search", "Where to?", "A typo in the station name"),
    ("trains", "Which train?", "\"Available\" that is not really available"),
    ("details", "Passenger details", "Forgot to tick \"seat us together\": Back"),
    ("review", "Review before paying", "The bay is held by someone else"),
    ("expiry", "The other group never pays", "Hold expires, the family is seated together"),
    ("pay", "Pay", "Double-click on Pay"),
    ("waitlist", "Meanwhile in 2A", "A cancellation and a waitlist that would get stuck"),
    ("ticket", "Tickets issued", "PNR lookup, day reports, every structure used"),
]


def _pax(name, age=30, gender="M"):
    return {"name": name, "age": age, "gender": gender, "pref": None}


def _berth(b):
    return f"{b['coach']}-{b['berth']} {b['type']}" if b else "—"


def _word(n):
    """2 -> 'two' (story text reads better in words for small counts)."""
    return ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] if 0 <= n <= 10 else str(n)


def _S(structure, why, complexity):
    return {"name": structure, "why": why, "complexity": complexity}


class StoryService:
    def __init__(self, system):
        self.sys = system
        self.ctx = {}
        self._sessions = []   # booking sessions the last replay started; ended before the next one
        self._sessions_of = None   # the BookingService they live in (POST /demo/reset makes a new one)

    # public ------------------------------------------------------------------
    def chapters(self):
        return [{"n": k, "id": c[0], "title": c[1], "edge": c[2]} for k, c in enumerate(CHAPTERS)]

    def run(self, k):
        """Wipe the story's run, replay chapters 0..k, return chapter k (and its inspector)."""
        if not 0 <= k < len(CHAPTERS):
            raise KeyError(f"no chapter {k}")
        if self._sessions_of is self.sys.booking:   # after a reset, ids restart: never end a stranger's
            for sid in self._sessions:
                self.sys.booking.end_session(sid)
        self._sessions, self._sessions_of = [], self.sys.booking
        self.sys.booking.purge_run(TRAIN, STORY_DATE)
        self.ctx = {}
        out = None
        for n in range(k + 1):
            out = getattr(self, "_" + CHAPTERS[n][0])()
        cid, title, edge = CHAPTERS[k]
        inspector = out.pop("inspector", [])
        result = dict(out, n=k, id=cid, title=title, edge=edge, total=len(CHAPTERS),
                      date=STORY_DATE.isoformat(), train=TRAIN)
        return result, inspector

    # helpers -----------------------------------------------------------------
    @property
    def date(self):
        return STORY_DATE.isoformat()

    def _book(self, frm, to, cls, people, **kw):
        t = self.sys.catalog.train(TRAIN)
        i, _ = t.stretch(frm, to)
        travel = (STORY_DATE + dt.timedelta(days=t.dep_day(i))).isoformat()
        return self.sys.booking.book(TRAIN, travel, frm, to, cls, people, **kw)

    def _sell(self, cls, berths, frm=FROM, to=TO, who="Passenger"):
        for k in range(0, len(berths), 6):
            chunk = berths[k:k + 6]
            self._book(frm, to, cls, [_pax(f"{who} {k + n + 1}") for n in range(len(chunk))], berths=chunk)

    def _start(self):
        """Start a booking session and remember it, so the next replay can end it."""
        sid = self.sys.booking.start_session()[0]["id"]
        self._sessions.append(sid)
        return sid

    @staticmethod
    def _coach_of(held):
        """'B3-41 LB' -> 'B3'"""
        return held.split("-")[0]

    @staticmethod
    def _bay_of(held, cls="3A"):
        """'B3-41 LB' -> 6 (bays numbered from 1, as on the coach map)"""
        return layout(cls).bay_of(int(held.split()[0].split("-")[1])) + 1

    def _map_coaches(self):
        """Coaches drawn on the coach map: the first 3A coach and the one with the free bay."""
        return [0, self.sys.catalog.train(TRAIN).classes["3A"] - 1]

    def _bays(self, held):
        return sorted({self._bay_of(h) for h in held})

    def _ij(self, frm=FROM, to=TO):
        return self.sys.catalog.train(TRAIN).stretch(frm, to)

    def _train_step(self, cls="3A"):
        return {"train": TRAIN, "from": FROM, "to": TO, "date": self.date, "class": cls}

    def _plan_group(self, cls="3A"):
        """Dry run of the group seating (holds nothing) to get the backtracking trace."""
        i, j = self._ij()
        alloc = self.sys.allocation
        best, tried = alloc.plan_group(TRAIN, STORY_DATE, cls, i, j, FAMILY)
        st = self.sys.inventory.state(TRAIN, STORY_DATE, cls)
        if best is None:
            return None, tried, payload("backtracking", "seat_group", "pruned search",
                                        {"type": "recursion", "result": "no group placement"})
        coach, r, t = best
        return r, tried, alloc.group_inspector(st, coach, r, t)

    def _coaches(self, cls, coaches, family=(), other=()):
        """Berth cells of some coaches for the coach-map visual: sold / held / family / free."""
        fam = {h.split()[0] for h in family}
        oth = {h.split()[0] for h in other}
        i, j = self._ij()
        st = self.sys.inventory.state(TRAIN, STORY_DATE, cls)
        out = []
        for c in coaches:
            label = st.layout.coach_label(c)
            bays = []
            for bay in st.layout.bays:
                cells = []
                for b, t in bay:
                    key = f"{label}-{b}"
                    state = ("family" if key in fam else "held" if key in oth
                             else "sold" if st.bits(c, b).any_in(i, j - 1) else "free")
                    cells.append({"berth": b, "type": t, "state": state})
                bays.append(cells)
            out.append({"coach": label, "bays": bays})
        return out

    # 0 -----------------------------------------------------------------------
    def _setup(self):
        lay3 = layout("3A")
        coaches3 = self.sys.catalog.train(TRAIN).classes["3A"]
        # 3A: the first coach keeps one free lower berth per bay; the last keeps bay FREE_BAY free.
        last = coaches3 - 1
        bay_berths = [b for b, _ in lay3.bays[FREE_BAY]]
        free3 = {(0, bay[0][0]) for bay in lay3.bays} | {(last, b) for b in bay_berths}
        self._sell("3A", [f"B{c + 1}-{b}" for c in range(coaches3) for b in range(1, lay3.berths + 1)
                          if (c, b) not in free3])
        self.ctx["free_coach"] = f"B{last + 1}"
        self.ctx["free_bay"] = FREE_BAY + 1
        self.ctx["free_bay_berths"] = [f"B{last + 1}-{b}" for b in bay_berths]
        # 1A: half the berths sold NDLS->BPL, the other half BPL->SBC (no berth free end to end).
        n1 = layout("1A").berths
        half = n1 // 2
        self._sell("1A", [f"H1-{b}" for b in range(1, half + 1)], FROM, "BPL")
        self._sell("1A", [f"H1-{b}" for b in range(half + 1, n1 + 1)], "BPL", TO)
        # 2A: full end to end, except the last berth, sold in two halves (Vikram, then Lata).
        n2 = layout("2A").berths
        split_berth = f"A1-{n2}"
        self._sell("2A", [f"A1-{b}" for b in range(1, n2)])
        vikram, _ = self._book(FROM, SPLIT_AT, "2A", [_pax("Vikram Rao", 50)], berths=[split_berth])
        self._book(SPLIT_AT, TO, "2A", [_pax("Lata Iyer", 44, "F")], berths=[split_berth])
        self.ctx["vikram"] = vikram["pnr"]
        self.ctx["split_berth"] = split_berth
        # Rohan's group reaches the payment page first, holding part of the free bay (not paid yet).
        bk = self.sys.booking
        sid = self._start()
        bk.push_step(sid, "train", self._train_step("3A"))
        bk.push_step(sid, "passengers", {"passengers": [_pax(f"Rohan's friend {n}") for n in range(1, ROHAN_GROUP)]
                                         + [_pax("Rohan Gupta", 27)],
                                         "berths": self.ctx["free_bay_berths"][:ROHAN_GROUP]})
        st, _ = bk.push_step(sid, "review", {})
        self.ctx["rohan"] = sid
        self.ctx["rohan_hold"] = st["review"]["hold"]["held"]

        train = self.sys.catalog.train(TRAIN)
        dep = train.stops[0]["dep"]
        i, j = self._ij()
        inv = self.sys.inventory
        rows = []
        for cls in ("1A", "2A", "3A", "SL"):
            a = inv.availability(TRAIN, STORY_DATE, cls, i, j)
            rows.append([cls, a["capacity"], a["booked_peak"], a["available"], a["status"]])
        t = Tracer()
        inv.availability(TRAIN, STORY_DATE, "3A", i, j, tracer=t)
        return {
            "headline": f"The train is already busy, and Rohan's group is holding {len(self.ctx['rohan_hold'])} "
                        "berths without paying.",
            "visual": {"kind": "classes", "rows": [{"cls": r[0], "capacity": r[1], "free": r[3], "status": r[4]}
                                                  for r in rows]},
            "screen": {
                "lede": f"Before the family opens the app, the {dep} {train.name} is already busy. "
                        "Everything below was booked through the same booking service the family will use.",
                "facts": [["Train", f"{TRAIN} {train.name}"],
                          ["Run", f"{STORY_DATE:%a} {DAY} {STORY_DATE.year}, {FROM} {dep}"],
                          ["Route", " → ".join(s["code"] for s in train.stops) + f" ({train.stops[-1]['km']:,} km)"],
                          ["Bookings already made", len(self.sys.booking.bookings_between(self.date, REPORT_TO)[0])]],
                "table": {"title": "Whole-trip availability NDLS → SBC",
                          "columns": ["Class", "Berths", "Busiest segment", "Free end to end", "Status"],
                          "rows": rows},
                "timeline": [
                    f"3A: coach B1 has one free lower berth in each bay; coach {self.ctx['free_coach']} has bay "
                    f"{self.ctx['free_bay']} ({self.ctx['free_bay_berths'][0]}..{self.ctx['free_bay_berths'][-1].split('-')[1]}) free.",
                    f"1A: H1-1..{half} are sold NDLS→BPL and H1-{half + 1}..{n1} BPL→SBC.",
                    f"2A: full, except {split_berth}, which is sold in two halves: Vikram NDLS→{SPLIT_AT} "
                    f"and Lata {SPLIT_AT}→SBC.",
                    f"Rohan's group of {_word(ROHAN_GROUP)} is on the payment page, holding {', '.join(self.ctx['rohan_hold'])} "
                    f"for {HOLD_SECONDS // 60} minutes.",
                ],
            },
            "explain": {
                "short": "Every berth is sold per stretch of the route: a bit array per berth, a segment tree per class.",
                "problem": "A train is not one pool of seats. Each berth is sold per segment of the route "
                           "(stop to stop), so the same berth can carry two passengers one after the other.",
                "fix": "Each class keeps a bit array per berth (one bit per segment) and a lazy segment tree over "
                       "the segments that counts how many berths are sold on each. A booking is a range update "
                       "on the tree and a bit-range set on the berth.",
                "structures": [
                    _S("2D array (seat matrix)", "coach × berth grid of every class", "O(1) access"),
                    _S("Bit array", "which segments of the route each berth is sold for", "O(segments) scan"),
                    _S("Segment tree (lazy)", "berths sold per segment; range +1 per booking", "O(log n) update/query"),
                    _S("Min-heap (holds)", "Rohan's unpaid hold, ordered by expiry time", "O(log n) push"),
                ],
            },
            "inspector": [inv.inspector(TRAIN, STORY_DATE, "3A", tracer=t, operation="query_max NDLS→SBC (3A)"),
                          bk.hold_inspector("Rohan's hold waits to expire")],
        }

    # 1 -----------------------------------------------------------------------
    def _search(self):
        q = "Bengalru"
        names = [s["name"] for s in self.sys.catalog.station_list]
        plain = [n for n in names if any(w.lower().startswith(q.lower()) for w in n.split())]
        res, insp = self.sys.search.suggest(q)
        found = res["stations"]
        return {
            "headline": f"Ravi types \"{q}\": one letter missing.",
            "big": {"simple": [str(len(plain)), "stations found"],
                    "railfix": [found[0]["code"] if found else "0", "found with one edit"]},
            "visual": {"kind": "typo", "typed": q, "matched": found[0]["matched"] if found else "",
                       "result": f"{found[0]['name']} ({found[0]['code']})" if found else ""},
            "screen": {
                "lede": f"Ravi types the destination in a hurry: \"{q}\" (the u is missing).",
                "compare": {
                    "simple": f"Exact prefix match over {len(names)} station names: {len(plain)} results. "
                              "\"No station found.\"",
                    "railfix": "No prefix matches, so the trie search allows one edit and suggests "
                               + ", ".join(f"{s['name']} ({s['code']})" for s in found) + ".",
                },
                "table": {"title": "Suggestions", "columns": ["Code", "Station", "Zone", "Matched word"],
                          "rows": [[s["code"], s["name"], s["zone"], s["matched"]] for s in found]},
                "facts": [["From", "NDLS New Delhi"], ["To", "SBC KSR Bengaluru City"], ["Mode", res["mode"]]],
            },
            "explain": {
                "short": "Trie: walk the prefix; if nothing matches, walk again allowing one edit.",
                "problem": "A plain prefix search fails on one wrong letter, and a list scan of every name "
                           "for every keystroke grows with the number of stations.",
                "fix": "Station names and codes are stored in a trie. The prefix walk costs the length of what was "
                       "typed. When it finds nothing, a depth-first walk of the trie with an edit budget of one "
                       "(insert, delete or replace a letter) finds \"Bengaluru\" and prunes every branch that "
                       "already needs a second edit.",
                "structures": [_S("Trie", "prefix walk, then fuzzy search with 1 edit", "O(L + k) prefix")],
            },
            "inspector": [insp],
        }

    # 2 -----------------------------------------------------------------------
    def _trains(self):
        rows, sort_insp = self.sys.search.direct_trains(FROM, TO, self.date, sort="departure")
        mine = next(r for r in rows if r["train"]["number"] == TRAIN)
        inv = self.sys.inventory
        i, j = self._ij()
        st = inv.state(TRAIN, STORY_DATE, "1A")
        counter = st.capacity - st.seg.query_max(i, j - 1)
        t = Tracer()
        a1 = inv.availability(TRAIN, STORY_DATE, "1A", i, j, tracer=t)
        plan = inv.split_plan(TRAIN, STORY_DATE, "1A", i, j) or []
        codes = [s["code"] for s in self.sys.catalog.train(TRAIN).stops]
        avail = {a["class"]: a for a in mine["availability"]}
        train = self.sys.catalog.train(TRAIN)
        fares = {c: self.sys.fare.fare_for_trip(train, c, i, j)["per_passenger"] for c in avail}
        h1 = inv.coach_view(TRAIN, STORY_DATE, "1A", 0, i, j)
        return {
            "headline": f"1A says {counter} berths are free, but none is free for the whole trip.",
            "big": {"simple": [f"AVAILABLE {counter}", "shown; waitlisted after paying"],
                    "railfix": [str(a1["available"]), "berths free end to end"]},
            "visual": {"kind": "segments", "title": "1A coach H1: each row is a berth, each column a stretch of the route",
                       "stops": codes,
                       "berths": [{"label": f"H1-{b['berth']}", "type": b["type"], "bits": b["bits"]}
                                  for b in h1["berths"]]},
            "screen": {
                "lede": f"{len(rows)} direct train{'s run' if len(rows) != 1 else ' runs'} {FROM} → {TO} on {LONG_DAY}. "
                        f"Ravi first looks at 1A on the {train.name}.",
                "table": {"title": f"{TRAIN} {train.name}, {FROM} {train.stops[0]['dep']} → {TO}",
                          "columns": ["Class", "Simple counter shows", "RailFix shows", "Fare"],
                          "rows": [[c, f"AVAILABLE {a['upper_bound']}" if a["upper_bound"] else "WAITLIST",
                                    a["status"], f"₹{fares[c]:,}"]
                                   for c, a in avail.items()]},
                "compare": {
                    "simple": f"1A: capacity minus the busiest segment = AVAILABLE {counter}. Ravi pays for "
                              f"{_word(len(FAMILY))}; no berth is free end to end, so all {_word(len(FAMILY))} tickets "
                              "come out waitlisted.",
                    "railfix": f"1A: {a1['status']}. The segment tree's {a1['upper_bound']} is only an upper bound; "
                               f"the berth scan finds {a1['available']} berths free for the whole trip. A berth-change "
                               f"plan exists ({' then '.join(f'{_berth(b)} {codes[x]}→{codes[y]}' for b, x, y in plan)}), "
                               f"but with a 68-year-old they pick 3A ({avail['3A']['status']}).",
                },
                "facts": [["Chosen", "20601, 3A, NDLS → SBC"], ["3A free end to end", avail["3A"]["available"]]],
            },
            "explain": {
                "short": "Segment tree gives a fast upper bound; the bit-array scan gives the exact count.",
                "problem": f"Counting \"capacity minus seats sold on the busiest segment\" says {counter} berths are "
                           "free in 1A. But the free berths are free on different halves of the trip, so none can be sold "
                           "for the whole journey: the passenger finds out only after paying.",
                "fix": "Two-level check. The segment tree answers \"is any segment full?\" in O(log n): if the "
                       "answer is yes, the class is sold out with no scan. Otherwise the berth bit arrays are "
                       "scanned for a berth whose bits are all clear on the stretch; that exact count is what is "
                       "shown. If none exists, a greedy interval cover finds the fewest berth changes. Results "
                       "are ordered by merge sort.",
                "structures": [
                    _S("Segment tree", "query_max over the trip's segments (upper bound)", "O(log n)"),
                    _S("Bit array", "exact check: berth free on every segment of the stretch", "O(berths × segs)"),
                    _S("Greedy interval cover", "fewest berth changes when no berth fits end to end", "O(changes × berths × segs)"),
                    _S("Merge sort", "train list ordered by departure (no built-in sort)", "O(n log n)"),
                ],
            },
            "inspector": [inv.inspector(TRAIN, STORY_DATE, "1A", tracer=t, operation="query_max NDLS→SBC (1A)"),
                          sort_insp],
        }

    # 3 -----------------------------------------------------------------------
    def _details(self):
        bk = self.sys.booking
        sid = self._start()
        self.ctx["sid"] = sid
        bk.push_step(sid, "train", self._train_step("3A"))
        bk.push_step(sid, "passengers", {"passengers": FAMILY, "together": False})
        _, i3 = bk.back(sid)
        st, i4 = bk.push_step(sid, "passengers", {"passengers": FAMILY, "together": True})
        return {
            "headline": "He forgot to tick \"seat us together\". Back pops one step; nothing is typed again.",
            "big": {"simple": [f"{len(FAMILY)} passengers", "typed again after Back"],
                    "railfix": ["0", "retyped: Back is a pop"]},
            "visual": {"kind": "stack", "frames": [
                {"label": "Next, Next", "items": ["train · 20601 3A", "passengers · together ✗"]},
                {"label": "Back = pop", "items": ["train · 20601 3A"], "popped": "passengers · together ✗"},
                {"label": "Next = push", "items": ["train · 20601 3A", "passengers · together ✓"]}]},
            "screen": {
                "lede": f"Ravi enters the {_word(len(FAMILY))} passengers, reaches the next page and realises he forgot to tick "
                        "\"Seat us together\". He presses Back.",
                "table": {"title": "Passengers", "columns": ["#", "Name", "Age", "Note"],
                          "rows": [[k + 1, p["name"], p["age"], "senior: needs a lower berth" if p["age"] >= 60
                                    else ("child" if p["age"] < 12 else "")] for k, p in enumerate(FAMILY)]},
                "timeline": [f"push train ({TRAIN}, 3A, {FROM}→{TO}, {DAY})",
                             f"push passengers ({len(FAMILY)} people, together = no)",
                             "Back: pop passengers. The train step underneath is untouched.",
                             f"push passengers ({len(FAMILY)} people, together = yes)"],
                "compare": {
                    "simple": f"The browser Back button reloads the form: the train choice and all {_word(len(FAMILY))} "
                              "passengers are typed again, or the page is resubmitted.",
                    "railfix": f"Back pops one step off the session's stack; the step below it is exactly as it "
                               f"was. Session {sid} now holds: {' → '.join(st['history'])}.",
                },
                "facts": [["Session", sid], ["Steps on the stack", len(st["history"])], ["Seat together", "yes"]],
            },
            "explain": {
                "short": "The booking session is a stack of steps: Next pushes, Back pops.",
                "problem": "Multi-page forms lose what was typed when the user goes back, or submit twice.",
                "fix": "Each booking session is a stack of steps (train → passengers → review). Next pushes, Back "
                       "pops, so the previous step is always on top, unchanged. Sessions are found by id in a "
                       "hash table.",
                "structures": [_S("Stack", "booking steps; Back = pop", "O(1) push/pop"),
                               _S("Hash table", "session id → session", "O(1) average")],
            },
            "inspector": [i3, i4],
        }

    # 4 -----------------------------------------------------------------------
    def _review(self):
        bk = self.sys.booking
        sid = self.ctx["sid"]
        _, tried, bt = self._plan_group()
        st, insp = bk.push_step(sid, "review", {})
        hold = st["review"]["hold"]
        fare, fare_insp = bk.session_fare(sid)
        held = hold["held"] if hold else []
        bays = self._bays(held)
        self.ctx["split_hold"] = held
        self.ctx["split_bays"] = len(bays)
        left = len(self.ctx["free_bay_berths"]) - len(self.ctx["rohan_hold"])
        return {
            "headline": "Rohan's unpaid group is sitting in the only free bay, so the family would be split.",
            "big": {"simple": [f"₹{fare['total']:,}", "paid before seeing the split"],
                    "railfix": ["₹0", "paid: the split is shown at review"]},
            "visual": {"kind": "coaches", "coaches": self._coaches("3A", self._map_coaches(), held, self.ctx["rohan_hold"])},
            "screen": {
                "lede": "Ravi reaches the review page. RailFix seats the group now, before any payment, and "
                        f"holds those berths for {HOLD_SECONDS // 60} minutes.",
                "facts": [["Fare per person", f"₹{fare['per_passenger']:,}"],
                          [f"Total for {len(FAMILY)}", f"₹{fare['total']:,}"],
                          ["Held for", f"{HOLD_SECONDS // 60} minutes"],
                          ["Bays used", f"{len(bays)} (bays {', '.join(map(str, bays))} of coach {self._coach_of(held[0]) if held else '—'})"]],
                "table": {"title": "Group search, coach by coach (backtracking)",
                          "columns": ["Coach", "Placement found", "Bays spanned", "Recursive calls"],
                          "rows": [[x["coach"], ", ".join(map(str, x["placement"])) if x["placement"] else "none",
                                    x["span"] or "—", x["calls"]] for x in tried]},
                "timeline": [f"Coach {self.ctx['free_coach']}, bay {self.ctx['free_bay']} would fit the family, "
                             f"but Rohan's unpaid group holds {', '.join(self.ctx['rohan_hold'])}: only {left} "
                             f"berth{'s are' if left != 1 else ' is'} left there.",
                             f"Best placement available now: {', '.join(held)}.",
                             f"The family would be split across {_word(len(bays))} bays. Ravi sees this before paying, "
                             "so he decides to wait and presses Back."],
                "compare": {
                    "simple": "No hold: the berths are chosen after payment. Ravi pays ₹" + f"{fare['total']:,}" +
                              " and only then sees the family split across the coach.",
                    "railfix": "Berths are chosen and held at review. Ravi sees the split first and pays nothing.",
                },
                "fare_lines": fare["lines"],
            },
            "explain": {
                "short": "Backtracking seats the group before payment; the hold goes on a min-heap by expiry time.",
                "problem": "Without a hold, two people can pay for the same berth, and a family learns where "
                           "they sit only after the money is gone.",
                "fix": "At review the group is seated by backtracking: for each coach it tries the narrowest window "
                       "of bays first, places the hardest passenger (the senior needing a lower berth) first, and "
                       "backtracks as soon as a placement fails. Those berths are marked sold in the segment tree "
                       "and the hold goes on a min-heap keyed by its expiry time. The fare is evaluated from an "
                       "expression tree.",
                "structures": [
                    _S("Backtracking", "group seating, pruned recursive search per coach", "pruned, ≤ bays × berths"),
                    _S("Min-heap", "unpaid holds by expiry time; the earliest is at the top", "O(log n) push, O(1) peek"),
                    _S("Expression tree", "base + km × rate + reservation + superfast", "O(nodes)"),
                    _S("Stack", "push review", "O(1)"),
                ],
            },
            "inspector": [bt] + (insp if isinstance(insp, list) else [insp]) + [fare_insp],
        }

    # 5 -----------------------------------------------------------------------
    def _expiry(self):
        bk = self.sys.booking
        sid = self.ctx["sid"]
        bk.back(sid)                         # Ravi goes back: his split hold is released
        before = bk.hold_inspector("holds before the clock moves")
        top = bk.hold_heap.peek() if not bk.hold_heap.is_empty() else None
        # Ten minutes pass for Rohan's hold only: other users' holds are left alone.
        expired = bk.expire_holds(now=bk.clock() + HOLD_SECONDS + 1, only={self.ctx["rohan"]})
        r, _, bt = self._plan_group()
        st, insp = bk.push_step(sid, "review", {})
        held = st["review"]["hold"]["held"]
        self.ctx["held"] = held
        bays = self._bays(held)
        senior = held[0]
        return {
            "headline": "Rohan never pays. His hold expires off the heap, and the family gets one bay.",
            "big": {"simple": [f"{self.ctx['split_bays']} bays", "family split, seats blocked"],
                    "railfix": [f"{len(bays)} bay{'s' if len(bays) != 1 else ''}", f"Asha on {senior.split()[0]} (lower)"]},
            "visual": {"kind": "coaches", "coaches": self._coaches("3A", self._map_coaches(), held),
                       "expired": self.ctx["rohan_hold"]},
            "screen": {
                "lede": f"{_word(HOLD_SECONDS // 60).capitalize()} minutes pass. Rohan's group never pays.",
                "timeline": [
                    "Back from review: the family's split hold is released at once (its heap entry is now stale).",
                    f"Top of the hold heap: session {top['sid'] if top else '—'}, the earliest expiry.",
                    f"+{HOLD_SECONDS // 60} min: the heap pops {len(expired)} live hold(s); "
                    f"{', '.join(self.ctx['rohan_hold'])} go back on sale.",
                    "Stale entries (released by Back) are skipped when they reach the top: lazy deletion.",
                    f"Ravi reviews again. Backtracking finds coach {self._coach_of(held[0])} "
                    f"bay {', '.join(map(str, bays))} in {r['calls']} calls: {', '.join(held)}.",
                    f"Asha (68) is placed first, on {senior}.",
                ],
                "table": {"title": "Seats now held for the Sharmas",
                          "columns": ["Passenger", "Age", "Berth"],
                          "rows": [[p["name"], p["age"], held[k]] for k, p in enumerate(FAMILY)]},
                "compare": {
                    "simple": "Abandoned carts keep their seats until a nightly clean-up, or forever; the "
                              "family books the split seats or nothing.",
                    "railfix": "The expired hold is popped off the heap the next time anyone books, and the "
                               "family gets one bay with a lower berth for Asha.",
                },
                "facts": [["Bays used", len(bays)], ["Asha's berth", senior], ["Hold expires in", f"{HOLD_SECONDS // 60} min"]],
            },
            "explain": {
                "short": "The min-heap pops expired holds in O(log n); backtracking then finds the whole bay.",
                "problem": "Unpaid carts block seats. Scanning every session to find expired ones on each request "
                           "costs O(sessions).",
                "fix": "Holds sit in a min-heap ordered by expiry time. Every booking call peeks at the top in O(1); "
                       "while the top has expired it is popped in O(log n) and its berths are released. Holds "
                       "already released by Back are left in the heap and skipped when they surface (lazy "
                       "deletion), so Back stays O(1). "
                       f"The family's second search then finds bay {self.ctx['free_bay']} whole.",
                "structures": [
                    _S("Min-heap", "expire holds in time order", "O(1) peek, O(log n) pop"),
                    _S("Backtracking", "seat the group again: one bay, senior on a lower berth", "pruned"),
                    _S("Segment tree", "released berths: range −1; held: range +1", "O(log n)"),
                ],
            },
            "inspector": [before, bt] + (insp if isinstance(insp, list) else [insp]),
        }

    # 6 -----------------------------------------------------------------------
    def _pay(self):
        bk = self.sys.booking
        sid = self.ctx["sid"]
        first, insp1 = bk.confirm(sid)
        second, insp2 = bk.confirm(sid)          # the impatient second click
        self.ctx["pnr"] = first["pnr"]
        rows = bk.bookings_between(self.date, REPORT_TO)[0]
        mine = [b for b in rows if b["train"] == TRAIN and any(p["name"] == "Ravi Sharma" for p in b["passengers"])]
        return {
            "headline": "The payment page is slow. Ravi clicks Pay twice.",
            "big": {"simple": ["2 tickets", f"₹{2 * first['total_fare']:,} charged"],
                    "railfix": ["1 ticket", f"₹{first['total_fare']:,} charged"]},
            "visual": {"kind": "clicks", "clicks": [
                {"label": "Click 1", "result": f"PNR {first['pnr']}", "note": "new booking"},
                {"label": "Click 2", "result": f"PNR {second['pnr']}",
                 "note": "same PNR, from the hash table" if second["pnr"] == first["pnr"] else "NEW PNR"}]},
            "screen": {
                "lede": "The payment page is slow. Ravi clicks Pay, then clicks it again.",
                "timeline": [f"Click 1: the held berths become a booking: PNR {first['pnr']}, {first['status']}.",
                             f"Click 2: session {sid} is already paid; the same PNR {second['pnr']} comes back.",
                             "The hold is swapped for the booking in one step, so nobody can take a berth in between."],
                "compare": {
                    "simple": f"Each click creates a booking: two PNRs, ₹{2 * first['total_fare']:,} charged.",
                    "railfix": f"One PNR, ₹{first['total_fare']:,} charged. The second click is answered from the "
                               "hash table.",
                },
                "facts": [["PNR", first["pnr"]], ["Status", first["status"]],
                          ["Tickets for the Sharmas", len(mine)], ["Charged", f"₹{first['total_fare']:,}"],
                          ["Second click", "same PNR" if second["pnr"] == first["pnr"] else "NEW PNR"]],
            },
            "explain": {
                "short": "Confirm is idempotent: the second click finds the PNR in the hash table.",
                "problem": "A retried payment request creates a second booking and a second charge.",
                "fix": "Confirm is idempotent: the session records its PNR when paid, so a second confirm looks "
                       "the PNR up in the hash table and returns it. The new booking is written to the PNR hash "
                       "table, the B+ tree (by journey date, for range reports) and two Fenwick trees (bookings "
                       "and revenue per day).",
                "structures": [
                    _S("Hash table (chaining)", "PNR → booking; session → PNR (idempotent pay)", "O(1) average"),
                    _S("B+ tree", "insert (journey date, PNR)", "O(log n)"),
                    _S("Fenwick tree", "revenue for the day += fare", "O(log n)"),
                    _S("Segment tree", "the held berths stay sold", "O(log n)"),
                ],
            },
            "inspector": insp2 + [i for i in insp1 if i["structure"] in ("hash_table", "bplus_tree", "fenwick_tree")],
        }

    # 7 -----------------------------------------------------------------------
    def _waitlist(self):
        bk = self.sys.booking
        w1, _ = self._book(FROM, TO, "2A", [_pax("Nikhil Jain", 40)])
        w2, _ = self._book("AGC", "BPL", "2A", [_pax("Fatima Khan", 36, "F")])
        w3, _ = self._book("BPL", "BSL", "2A", [_pax("Joseph D'Souza", 58)])
        waiters = [w1, w2, w3]
        names = {w["pnr"]: w["passengers"][0]["name"] for w in waiters}
        stretch = {w["pnr"]: f"{w['from']}→{w['to']}" for w in waiters}
        before = {w["pnr"]: w["passengers"][0]["current"] for w in waiters}
        x = bk.get(self.ctx["vikram"])
        freed = (x["i"], x["j"])
        head_fits = w1["i"] >= freed[0] and w1["j"] <= freed[1]
        res, insp = bk.cancel(self.ctx["vikram"])
        confirmed = [p for p in res["promoted"] if p["berth"]]
        self.ctx["fatima"] = w2["pnr"]
        after = {w["pnr"]: bk.status(w["pnr"])[0]["passengers"][0]["current"] for w in waiters}
        t = self.sys.catalog.train(TRAIN)
        km = lambda a, b: t.stops[b]["km"] - t.stops[a]["km"]   # noqa: E731
        used = sum(km(w["i"], w["j"]) for w in waiters if any(p["pnr"] == w["pnr"] for p in confirmed))
        stops = [s["code"] for s in t.stops]
        ok = {p["pnr"] for p in confirmed}
        berth = self.ctx["split_berth"]
        vik = f"{stops[freed[0]]} → {stops[freed[1]]}"
        head = names[w1["pnr"]].split()[0]
        others = len(confirmed) - (1 if w1["pnr"] in ok else 0)
        who = " and ".join(f"{names[p['pnr']]} ({stretch[p['pnr']]})" for p in confirmed)
        fit = {1: "fits", 2: "both fit"}.get(len(confirmed), f"all {_word(len(confirmed))} fit")
        return {
            "headline": f"Vikram cancels {vik}. The first person waiting "
                        + ("fits." if head_fits else
                           f"doesn't fit; the next {_word(others)} do{'es' if others == 1 else ''}."),
            "big": {"simple": [f"{1 if head_fits else 0} confirmed", f"{berth} empty for {km(*freed):,} km"],
                    "railfix": [f"{len(confirmed)} confirmed", f"only {km(*freed) - used:,} km empty"]},
            "visual": {"kind": "berthline", "berth": berth, "stops": stops,
                       "pieces": [{"name": "Vikram (cancelled)", "a": freed[0], "b": freed[1], "state": "cancelled"},
                                  {"name": "Lata", "a": freed[1], "b": len(stops) - 1, "state": "sold"}]
                       + [{"name": names[w["pnr"]].split()[0], "a": w["i"], "b": w["j"], "state": "promoted"}
                          for w in waiters if w["pnr"] in ok],
                       "queue": [{"name": names[w["pnr"]], "journey": stretch[w["pnr"]], "was": before[w["pnr"]],
                                  "now": after[w["pnr"]], "ok": w["pnr"] in ok} for w in waiters]},
            "screen": {
                "lede": f"While the Sharmas pack, 2A is full. {_word(len(waiters)).capitalize()} more people book it "
                        f"and go on RAC / the waitlist. Then Vikram cancels his {vik} ticket on {berth}.",
                "table": {"title": "2A waitlist before and after Vikram cancels",
                          "columns": ["Passenger", "Journey", "Before", "After"],
                          "rows": [[names[w["pnr"]], f"{w['from']} → {w['to']}", before[w["pnr"]], after[w["pnr"]]]
                                   for w in waiters]},
                "compare": {
                    "simple": f"Strict first in line: {before[w1['pnr']]} {head} needs {stretch[w1['pnr']]}, which the "
                              f"freed {vik.replace(' ', '')} berth cannot cover, so nobody moves. {berth} runs empty "
                              f"for {km(*freed):,} km.",
                    "railfix": f"{head} is skipped but keeps his place. {who} {fit} inside the freed stretch and "
                               f"{'are' if len(confirmed) != 1 else 'is'} confirmed on "
                               f"{_berth(confirmed[0]['berth']) if confirmed else '—'}"
                               + (", one after the other." if len(confirmed) > 1 else "."),
                },
                "facts": [["Refund to Vikram", f"₹{res['refund']:,}"],
                          ["Confirmed from waitlist", f"{len(confirmed)} (simple system: {1 if head_fits else 0})"],
                          ["Berth-km left empty", f"{km(*freed) - used:,} (simple system: {km(*freed):,})"]],
            },
            "explain": {
                "short": "Each waiting passenger is tried against the freed stretch; whoever fits is seated.",
                "problem": "A first-in-line waitlist stops at the first person who doesn't fit the freed berth, "
                           "so people behind who would fit stay waitlisted and the berth travels empty.",
                "fix": f"Cancelling clears the berth's bits for {vik.replace(' ', '')} and does a range −1 on the "
                       "segment tree. Promotion then walks the quota max-heap and the general queue in order and "
                       "tries each waiting passenger against the freed segments: anyone who fits is seated, anyone "
                       "who doesn't keeps their place. "
                       + " and ".join(f"{names[p['pnr']].split()[0]} ({stretch[p['pnr']]})" for p in confirmed)
                       + (f" share {berth}." if len(confirmed) > 1 else f" gets {berth}." if confirmed else ""),
                "structures": [
                    _S("Linked queue", "general waitlist, first come first served", "O(1) enqueue/dequeue"),
                    _S("Max-heap", "quota waitlists (senior, ladies) by priority", "O(log n)"),
                    _S("Segment tree + bit array", "does the waiter's stretch fit the freed berth?", "O(log n) + O(segs)"),
                ],
            },
            "inspector": insp,
        }

    # 8 -----------------------------------------------------------------------
    def _ticket(self):
        bk = self.sys.booking
        b, insp = bk.status(self.ctx["pnr"])
        f, _ = bk.status(self.ctx["fatima"])
        rows, bp = bk.bookings_between(self.date, self.date)
        mine = [r for r in rows if r["train"] == TRAIN]
        day = bk._day_index(self.date)
        t = Tracer()
        bk.daily_revenue.tracer = t
        try:
            revenue = bk.daily_revenue.range_sum(day, day)
        finally:
            bk.daily_revenue.tracer = NULL_TRACER
        fen = payload("fenwick_tree", f"revenue on {self.date} (prefix sums)", "O(log n)",
                      bk.daily_revenue.snapshot(), t)
        return {
            "headline": "Tickets issued.",
            "screen": {
                "lede": "Ticket issued. Ravi checks the PNR from his phone; Fatima, promoted from the waitlist, "
                        "checks hers.",
                "ticket": b,
                "tickets": [f],
                "facts": [["PNR lookup", "hash table get, O(1)"],
                          [f"Bookings starting {DAY} on {TRAIN}", len(mine)],
                          [f"Revenue booked for {DAY} (all trains)", f"₹{revenue:,}"]],
                "summary": [
                    ["Typo in the station name", "Trie, fuzzy search with 1 edit"],
                    ["\"Available\" but no berth free end to end", "Segment tree + bit array, greedy cover"],
                    ["Back loses the form", "Stack of booking steps"],
                    ["Family learns of a split only after paying", "Backtracking + hold before payment"],
                    ["Abandoned carts block seats", "Min-heap of holds by expiry, lazy deletion"],
                    ["Senior on an upper berth", "Hardest-first placement (lower berth for 60+)"],
                    ["Double click on Pay", "Hash table, idempotent confirm"],
                    ["Waitlist stuck behind someone who doesn't fit", "Linked queue + max-heap, segment-wise promotion"],
                    ["Find a ticket / report a day", "Hash table, B+ tree range scan, Fenwick prefix sums"],
                ],
            },
            "explain": {
                "short": "PNR: hash table, O(1). Day report: B+ tree range scan. Revenue: Fenwick prefix sums.",
                "problem": "The ticket has to be found instantly by PNR, and the railway needs per-day reports "
                           "without scanning every booking.",
                "fix": "PNR status is a hash-table get (chaining, O(1) average). The day's bookings come from a "
                       f"B+ tree range scan: descend to the first leaf for {DAY}, then follow the leaf links. "
                       "Revenue per day is a Fenwick tree prefix-sum difference.",
                "structures": [
                    _S("Hash table", "PNR → booking", "O(1) average"),
                    _S("B+ tree", "bookings by date: range scan over linked leaves", "O(log n + k)"),
                    _S("Fenwick tree", "revenue per day, prefix sums", "O(log n)"),
                ],
            },
            "inspector": [insp, bp, fen],
        }
