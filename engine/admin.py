"""AdminService: platforms, zones, track blocks, the train index, reports, undo.

* platforms:  per station, one BST per platform of [arrive, leave) minute slots of
              the day; slots on a platform never overlap, so a clash check is the
              floor neighbour plus a key range (O(h + k)); a train goes on the least
              busy platform with no clash
* zones:      BinaryTree (left child = first child, right = next sibling)
              Indian Railways -> zone -> division -> station
* block track: recursive DFS over the track graph with the blocked edges removed
              finds stations cut off from the main network
* train index: catalog BST built balanced (middle key first) plus a plain BST fed the
              same keys in sorted order, to show why the build order matters
* reports:    per-day booking and revenue arrays; BST date range
* undo:       a Stack of (description, undo function) for every admin change
"""

from core.binary_tree import BinaryTree
from core.bst import BST
from core.graph_algos import blocked_set, dfs_components
from core.hash_table import HashTable
from core.stack import Stack, StackEmpty
from core.tracer import NULL_TRACER, Tracer
from engine.booking import DAY0, BookingError
from engine.catalog import Train, hhmm, parse_date
from engine.inspector import payload

DAY = 1440
TERMINAL_DWELL = 30
TYPE_SPEED = {"Rajdhani": 0.80, "Shatabdi": 0.80, "Superfast": 0.90, "Express": 1.00, "Mail": 1.05}
TYPE_HALT = {"Rajdhani": 10, "Shatabdi": 5, "Superfast": 10, "Express": 10, "Mail": 15}
TYPE_CLASSES = {
    "Rajdhani": {"3A": 4, "2A": 2, "1A": 1},
    "Shatabdi": {"CC": 4},
    "Superfast": {"SL": 6, "3A": 3, "2A": 1, "1A": 1},
    "Express": {"SL": 6, "3A": 2, "2A": 1},
    "Mail": {"SL": 6, "3A": 2, "2A": 1},
}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _pieces(lo, hi):
    """Split an interval on the 24-hour clock at midnight."""
    lo, hi = lo % DAY, lo % DAY + (hi - lo)
    if hi <= DAY:
        return [(lo, hi)]
    return [(lo, DAY), (0, hi - DAY)]


class PlatformSlots:
    """One platform's occupied [lo, hi) minute slots in a BST keyed (lo, hi, n).

    Slots on a platform never overlap, so the only slots that can clash with
    [lo, hi) are the one starting just before lo (floor) and those starting
    inside [lo, hi) (a key range). O(h + k).
    """

    def __init__(self):
        self.tree = BST()
        self._n = 0

    @property
    def tracer(self):
        return self.tree.tracer

    @tracer.setter
    def tracer(self, t):
        self.tree.tracer = t

    def insert(self, lo, hi, item=None):
        self._n += 1
        key = (lo, hi, self._n)
        self.tree.insert(key, item)
        return key

    def delete(self, handle):
        self.tree.delete(handle)

    def overlaps(self, lo, hi):
        out = []
        before = self.tree.floor((lo, -1, -1))
        if before is not None and before[0][1] > lo:
            out.append((before[0][0], before[0][1], before[1]))
        for (a, b, _), item in self.tree.range((lo, -1, -1), (hi - 1, DAY * 2, 1 << 30)):
            if a < hi and b > lo:
                out.append((a, b, item))
        return out

    def any_overlap(self, lo, hi):
        found = self.overlaps(lo, hi)
        return found[0] if found else None

    def items(self):
        return [(a, b, item) for (a, b, _), item in self.tree.inorder()]

    def __len__(self):
        return len(self.tree)

    def check_invariants(self):
        """BST order holds and no two slots overlap."""
        self.tree.check_invariants()
        slots = self.items()
        for (a1, b1, _), (a2, b2, _) in zip(slots, slots[1:]):
            if a2 < b1:
                raise AssertionError(f"slots {a1}-{b1} and {a2}-{b2} overlap")
        return True

    def snapshot(self):
        s = self.tree.snapshot(max_nodes=63)
        s["note"] = "keys are (from minute, to minute, n)"
        return s


class AdminService:
    def __init__(self, catalog, search, booking):
        self.catalog = catalog
        self.search = search
        self.booking = booking
        self.undo_stack = Stack(label=lambda a: a["action"])
        self.blocked = []   # list of (a, b) code pairs
        self._build_zones()
        self._build_platforms()
        self.bst = BST()
        for number in self.catalog.trains.keys():  # sorted order -> a skewed BST
            self.bst.insert(number)

    # zones -------------------------------------------------------------------
    def _build_zones(self):
        z = BinaryTree("IR", "Indian Railways")
        zone_nodes = HashTable()
        div_nodes = HashTable()
        for code, name in self.catalog.zones.items():
            zone_nodes.put(code, z.add_child(z.root, code, name))
        for s in self.catalog.station_list:
            key = f"{s['zone']}/{s['division']}"
            d = div_nodes.get(key)
            if d is None:
                d = z.add_child(zone_nodes.get(s["zone"]), key, s["division"])
                div_nodes.put(key, d)
            z.add_child(d, s["code"], s["name"], data={"platforms": s["platforms"]})
        self.zones = z

    def zone_tree(self, focus=None):
        t = Tracer()
        self.zones.tracer = t
        path = self.zones.path_to(focus) if focus else None
        self.zones.tracer = NULL_TRACER
        snap = self.zones.snapshot(max_depth=3)
        counts = [{"zone": n.id, "name": n.label, "stations": len(self.zones.leaves_under(n.id))}
                  for n in self.zones.root.children()]
        return {"tree": snap["root"], "zones": counts, "path": path,
                "traversals": {"preorder": self.zones.binary_preorder()[:12],
                               "inorder": self.zones.binary_inorder()[:12],
                               "postorder": self.zones.binary_postorder()[:12],
                               "levelorder": self.zones.binary_levelorder()[:12]},
                "binary_height": self.zones.binary_height(), "leaves": self.zones.count_leaves(),
                "nodes": len(self.zones)}, payload(
            "binary_tree", f"path_to({focus})" if focus else "left child = first child, right = next sibling",
            "O(n)", self.zones.binary_snapshot(), t)

    # platforms ---------------------------------------------------------------
    def _build_platforms(self):
        self.platforms = HashTable()  # station -> list of PlatformSlots (a BST each), one per platform
        for s in self.catalog.station_list:
            self.platforms.put(s["code"], [PlatformSlots() for _ in range(s["platforms"])])
        self.unplaced = []
        for train in self.catalog.all_trains():
            self._place_train(train)

    def _stay(self, train, k):
        stop = train.stops[k]
        if stop["arr_min"] is None:
            return stop["dep_min"] - TERMINAL_DWELL, stop["dep_min"]
        if stop["dep_min"] is None:
            return stop["arr_min"], stop["arr_min"] + TERMINAL_DWELL
        return stop["arr_min"], stop["dep_min"]

    def _fits(self, tree, pieces):
        for lo, hi in pieces:
            if tree.any_overlap(lo, hi) is not None:
                return False
        return True

    def _place_train(self, train):
        handles = []
        for k, stop in enumerate(train.stops):
            lo, hi = self._stay(train, k)
            pieces = _pieces(lo, hi)
            trees = self.platforms.get(stop["code"])
            # least busy platform with no clash (keeps platform 1 from taking everything)
            best = None
            for p, tree in enumerate(trees):
                if self._fits(tree, pieces) and (best is None or len(tree) < len(trees[best])):
                    best = p
            if best is not None:
                for a, b in pieces:
                    h = trees[best].insert(a, b, {"train": train.number, "name": train.name,
                                                  "arr": stop["arr"], "dep": stop["dep"]})
                    handles.append((stop["code"], best, h))
            else:
                self.unplaced.append({"station": stop["code"], "train": train.number})
        return handles

    def platform_timeline(self, station):
        s = self.catalog.station(station)
        trees = self.platforms.get(station)
        out = []
        for p, tree in enumerate(trees):
            out.append({"platform": p + 1, "slots": [
                {"from": lo, "to": hi, "from_hhmm": hhmm(lo), "to_hhmm": hhmm(hi % DAY if hi < DAY else hi - 1),
                 **(item or {})} for lo, hi, item in tree.items()]})
        busiest = max(range(len(trees)), key=lambda p: len(trees[p]))
        return {"station": station, "name": s["name"], "platforms": out}, payload(
            "bst", f"platform {busiest + 1}: slots keyed by start minute", "O(h + k) clash check",
            trees[busiest].snapshot())

    def assign_platform(self, station, platform, train, start, end):
        """Put `train` on `platform` (1-based) from start to end ("HH:MM"); reject clashes."""
        trees = self.platforms.get(station)
        if trees is None:
            raise KeyError(f"unknown station {station}")
        if not 1 <= platform <= len(trees):
            raise BookingError(f"{station} has platforms 1–{len(trees)}")
        lo, hi = _minutes(start), _minutes(end)
        if hi <= lo:
            hi += DAY  # past midnight
        tree = trees[platform - 1]
        t = Tracer()
        tree.tracer = t
        pieces = _pieces(lo, hi)
        clashes = []
        for a, b in pieces:
            clashes += tree.overlaps(a, b)
        tree.tracer = NULL_TRACER
        insp = payload("bst", "clash check: floor + range", "O(h + k)", tree.snapshot(), t)
        if clashes:
            names = ", ".join(f"{c[2]['train']} ({hhmm(c[0])}–{hhmm(c[1])})" for c in clashes)
            return {"ok": False, "clashes": [dict(c[2], **{"from": c[0], "to": c[1]}) for c in clashes],
                    "message": f"Platform {platform} is taken by {names}"}, insp
        item = {"train": str(train), "name": "manual slot", "arr": start, "dep": end}
        handles = [tree.insert(a, b, item) for a, b in pieces]

        def undo():
            for h in handles:
                tree.delete(h)

        self._push_undo(f"platform {platform} at {station} for {train}", undo)
        return {"ok": True, "station": station, "platform": platform, "train": str(train),
                "from": start, "to": end}, payload("bst", "insert slot", "O(h)", tree.snapshot(), t)

    # track blocks ------------------------------------------------------------
    def block_track(self, a, b):
        g = self.catalog.track_graph
        if not g.has_edge(a, b):
            raise BookingError(f"no track between {a} and {b}")
        pair = (a, b)
        if any({a, b} == {x, y} for x, y in self.blocked):
            raise BookingError(f"{a}-{b} is already blocked")
        self.blocked.append(pair)
        result, insp = self._network_state()

        def undo():
            self.blocked.remove(pair)

        self._push_undo(f"block {a}-{b}", undo)
        return result, insp

    def _network_state(self):
        g = self.catalog.track_graph
        t = Tracer(max_steps=400)
        comp, count = dfs_components(g, blocked_set(self.blocked), tracer=t)
        sizes = [0] * count
        for c in comp:
            sizes[c] += 1
        main = max(range(count), key=lambda c: sizes[c])
        cut = [g.key_of(v) for v in range(g.vertex_count()) if comp[v] != main]
        affected = []
        for train in self.catalog.all_trains():
            for x, y in zip(train.stops, train.stops[1:]):
                if any({x["code"], y["code"]} == {p, q} for p, q in self.blocked):
                    affected.append(train.number)
                    break
        return {"blocked": [list(p) for p in self.blocked], "components": count, "cut_off": cut,
                "affected_trains": affected}, payload(
            "dfs", "dfs_components (recursive)", "O(V + E)",
            {"type": "graph_search", "visited": [s["node"] for s in t.steps if s["op"] == "enter"],
             "cut_off": cut, "blocked": [list(p) for p in self.blocked]}, t)

    def network_state(self):
        return self._network_state()

    # trains ------------------------------------------------------------------
    def add_train(self, number, name, ttype, route, departs, runs_on=None):
        number = str(number)
        if not (number.isdigit() and len(number) == 5):
            raise BookingError("train number must be 5 digits")
        if self.catalog.trains.contains(number):
            raise BookingError(f"train {number} already exists")
        if ttype not in TYPE_SPEED:
            raise BookingError(f"type must be one of {list(TYPE_SPEED)}")
        raw = self._build_raw(number, name, ttype, route, departs, runs_on or DAYS)
        train = Train(raw)
        t_idx, t_bst = Tracer(), Tracer()
        self.catalog.trains.tracer = t_idx
        self.catalog.trains.insert(number, train)
        self.catalog.trains.tracer = NULL_TRACER
        self.bst.tracer = t_bst
        self.bst.insert(number)
        self.bst.tracer = NULL_TRACER
        handles = self._place_train(train)
        self.search.ride_graph = self.search._build_ride_graph()
        idx_c, bst_c = t_idx.counters, t_bst.counters

        def undo():
            self.catalog.trains.delete(number)
            self.bst.delete(number)
            for code, p, h in handles:
                self.platforms.get(code)[p].delete(h)
            self.search.ride_graph = self.search._build_ride_graph()

        self._push_undo(f"add train {number}", undo)
        result = {"train": train.summary(), "stops": train.stops,
                  "balanced": {"height": self.catalog.trains.height(), "comparisons": idx_c.get("comparisons", 0)},
                  "bst": {"height": self.bst.height(), "comparisons": bst_c.get("comparisons", 0)}}
        return result, [payload("bst", f"insert {number} into the balanced-built index", "O(h), h ~ log n",
                                self.catalog.trains.snapshot(), t_idx),
                        payload("bst", f"insert {number} (sorted-order BST)", "O(h), h up to n", self.bst.snapshot(), t_bst)]

    def _build_raw(self, number, name, ttype, route, departs, runs_on):
        codes = [c.upper() for c in route]
        if len(codes) < 2 or len(set(codes)) != len(codes):
            raise BookingError("route needs 2+ different stations")
        tracks = HashTable()
        for tr in self.catalog.tracks:
            tracks.put((tr["a"], tr["b"]), tr)
            tracks.put((tr["b"], tr["a"]), tr)
        t = _minutes(departs)
        km, stops = 0, []
        for k, code in enumerate(codes):
            self.catalog.station(code)
            if k > 0:
                tr = tracks.get((codes[k - 1], code))
                if tr is None:
                    raise BookingError(f"no track between {codes[k - 1]} and {code}")
                t += max(5, round(tr["minutes"] * TYPE_SPEED[ttype] / 5) * 5)
                km += tr["km"]
            arr = None if k == 0 else t
            if 0 < k < len(codes) - 1:
                t += TYPE_HALT[ttype]
            dep = None if k == len(codes) - 1 else t
            stops.append({"code": code, "arr": None if arr is None else hhmm(arr),
                          "dep": None if dep is None else hhmm(dep), "arr_min": arr, "dep_min": dep,
                          "day": (arr if arr is not None else dep) // DAY, "km": km})
        return {"number": number, "name": name.strip() or f"Train {number}", "type": ttype,
                "classes": TYPE_CLASSES[ttype], "runs_on": runs_on, "stops": stops}

    def train_index(self):
        return {"balanced_height": self.catalog.trains.height(), "bst_height": self.bst.height(),
                "trains": len(self.catalog.trains)}, [
            payload("bst", "train-number index (built middle key first)", "O(log n)", self.catalog.trains.snapshot()),
            payload("bst", "same keys, inserted in sorted order", "O(n) when skewed", self.bst.snapshot())]

    @staticmethod
    def compare_trees(n=1000):
        """Keys 0..n-1 into a BST two ways: in sorted order, and middle key first (build_balanced)."""
        if not 1 <= n <= 2_000:  # a skewed BST costs n^2 / 2 comparisons
            raise BookingError("n must be 1–2000")
        ta, tb = Tracer(enabled=True, max_steps=0), Tracer(enabled=True, max_steps=0)
        balanced = BST.build_balanced([(k, None) for k in range(n)], tracer=ta)
        bst = BST(tracer=tb)
        for k in range(n):
            bst.insert(k)
        return {"n": n, "balanced": {"height": balanced.height(), "comparisons": ta.counters.get("comparisons", 0)},
                "bst": {"height": bst.height(), "comparisons": tb.counters.get("comparisons", 0)}}

    # reports -----------------------------------------------------------------
    def revenue(self, d1, d2):
        b = self.booking
        i, j = b._day_index(d1), b._day_index(d2)
        if j < i:
            raise BookingError("end date is before start date")
        total = b.daily_revenue.range_sum(i, j)
        days = []
        for k in range(i, j + 1):
            day = parse_date(DAY0).toordinal() + k
            days.append({"date": _from_ordinal(day), "bookings": b.daily_count.value(k),
                         "revenue": b.daily_revenue.value(k)})
        return {"from": str(parse_date(d1)), "to": str(parse_date(d2)), "days": days, "total_revenue": total,
                "total_bookings": b.daily_count.range_sum(i, j)}, payload(
            "array", f"sum revenue[day {i} .. day {j}]", "O(days)",
            b.daily_revenue.snapshot(i, j))

    def bookings(self, d1, d2):
        rows, insp = self.booking.bookings_between(d1, d2)
        brief = [{"pnr": r["pnr"], "date": r["date"], "train": r["train"], "from": r["from"], "to": r["to"],
                  "class": r["class"], "passengers": len(r["passengers"]), "status": r["status"],
                  "fare": r["total_fare"]} for r in rows]
        return {"count": len(brief), "bookings": brief}, insp

    # undo --------------------------------------------------------------------
    def _push_undo(self, action, fn):
        self.undo_stack.push({"action": action, "undo": fn})

    def undo(self):
        t = Tracer()
        self.undo_stack.tracer = t
        try:
            entry = self.undo_stack.pop()
        except StackEmpty:
            raise BookingError("nothing to undo")
        finally:
            self.undo_stack.tracer = NULL_TRACER
        entry["undo"]()
        return {"undone": entry["action"], "remaining": [e["action"] for e in self.undo_stack.to_list()]}, \
            payload("stack", "pop (undo)", "O(1)", self.undo_stack.snapshot(), t)

    def history(self):
        return [e["action"] for e in self.undo_stack.to_list()]


def _minutes(hhmm_text):
    try:
        h, m = str(hhmm_text).split(":")
        h, m = int(h), int(m)
    except ValueError:
        raise BookingError(f"time must be HH:MM, got {hhmm_text!r}")
    if not (0 <= h < 24 and 0 <= m < 60):
        raise BookingError(f"time must be HH:MM, got {hhmm_text!r}")
    return h * 60 + m


def _from_ordinal(n):
    import datetime as dt
    return dt.date.fromordinal(n).isoformat()
