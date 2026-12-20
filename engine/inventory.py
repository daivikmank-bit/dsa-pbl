"""InventoryService: which berths are free on which stretch of the route.

For each (train, start date, class) there is one SeatState:

* a SeatMatrix (coach x berth) whose cells are BitArrays, one bit per route
  segment: bit k set = the berth is sold for segment k (stop k -> k+1)
* a SegmentTree over segments counting booked berths per segment

The segment tree answers "is anything left on stretch i..j?" in O(log n):
if query_max(i, j-1) >= capacity the stretch is sold out. Because seats can be
fragmented (berth A sold for the first half, berth B for the second), a free
count below capacity is an upper bound; the berth scan finds the real berth
and is the source of truth for allocation. Best fit keeps fragmentation low.
"""

from core.array2d import SeatMatrix
from core.bitarray import BitArray
from core.hash_table import HashTable
from core.segment_tree import SegmentTree
from core.tracer import NULL_TRACER, Tracer
from engine.catalog import parse_date
from engine.inspector import payload
from engine.layouts import layout


class SeatClash(Exception):
    """A berth was asked for a stretch where it is already sold."""


class SeatState:
    def __init__(self, train, cls):
        if cls not in train.classes:
            raise KeyError(f"train {train.number} has no {cls} class")
        self.train = train
        self.cls = cls
        self.layout = layout(cls)
        self.coaches = train.classes[cls]
        self.segments = train.segments
        self.capacity = self.coaches * self.layout.berths
        labels = [self.layout.coach_label(c) for c in range(self.coaches)]
        self.matrix = SeatMatrix(self.coaches, self.layout.berths, coach_labels=labels)
        for c in range(self.coaches):
            for b in range(self.layout.berths):
                self.matrix.set(c, b, BitArray(self.segments))
        self.seg = SegmentTree(self.segments)

    def bits(self, coach, berth):
        """BitArray for coach index (0-based) and berth number (1-based)."""
        return self.matrix.get(coach, berth - 1)

    def berth_info(self, coach, berth):
        return {"coach": self.layout.coach_label(coach), "coach_index": coach,
                "berth": berth, "type": self.layout.type_of(berth)}


class InventoryService:
    def __init__(self, catalog):
        self.catalog = catalog
        self._states = HashTable()

    # state ---------------------------------------------------------------
    def state(self, number, start_date, cls):
        key = (str(number), parse_date(start_date).isoformat(), cls)
        st = self._states.get(key)
        if st is None:
            st = SeatState(self.catalog.train(number), cls)
            self._states.put(key, st)
        return st

    def reset(self):
        self._states = HashTable()

    def drop(self, number, start_date, cls):
        """Forget one run's seats (used to re-run a demo scenario from empty)."""
        key = (str(number), parse_date(start_date).isoformat(), cls)
        if key in self._states:
            self._states.delete(key)

    # availability: segment tree first, berth scan to confirm --------------
    def availability(self, number, start_date, cls, i, j, tracer=None):
        """Status for stretch i..j.

        The segment tree gives an upper bound in O(log n): if the busiest segment is
        full, nothing fits. A count below capacity can still be fragmented (berth A
        sold for the first half, berth B for the second), so the number shown is the
        exact count of berths free for the whole stretch, from the berth scan. When
        no single berth is free but the stretch can be covered by changing berth,
        the status says so instead of promising seats that cannot be sold.
        """
        st = self.state(number, start_date, cls)
        if tracer is not None:
            st.seg.tracer = tracer
        booked = st.seg.query_max(i, j - 1)
        st.seg.tracer = NULL_TRACER
        upper = max(0, st.capacity - booked)
        exact = self.exact_free_count(number, start_date, cls, i, j) if upper else 0
        out = {"class": cls, "capacity": st.capacity, "booked_peak": booked,
               "upper_bound": upper, "available": exact}
        if exact:
            out["status"] = f"AVAILABLE {exact}"
        elif upper and self.split_plan(number, start_date, cls, i, j) is not None:
            out["status"] = "BERTH CHANGE"
        else:
            out["status"] = "WAITLIST"
        return out

    def split_plan(self, number, start_date, cls, i, j):
        """Fewest berths that cover i..j when no single berth is free for all of it.

        Greedy interval cover: from the current stop, take the free berth whose free
        run reaches furthest, jump to where it ends, repeat. Taking the furthest
        reach each time is optimal (no plan with fewer changes exists).
        O(changes x berths x segments). Returns [(berth info, from, to)] or None.
        """
        st = self.state(number, start_date, cls)
        plan, at = [], i
        while at < j:
            best, reach = None, at
            for c in range(st.coaches):
                for b in range(1, st.layout.berths + 1):
                    bits = st.bits(c, b)
                    k = at
                    while k < j and not bits.get(k):
                        k += 1
                    if k > reach:
                        best, reach = (c, b), k
            if best is None:
                return None
            plan.append((st.berth_info(*best), at, reach))
            at = reach
        return plan

    # berth scan (source of truth) ----------------------------------------
    def free_berths(self, number, start_date, cls, i, j):
        """Every berth free on all of segments i..j-1, with its free-gap length."""
        st = self.state(number, start_date, cls)
        out = []
        for c in range(st.coaches):
            for b in range(1, st.layout.berths + 1):
                bits = st.bits(c, b)
                if not bits.any_in(i, j - 1):
                    info = st.berth_info(c, b)
                    info["gap"] = bits.free_gap(i, j - 1)
                    out.append(info)
        return out

    def exact_free_count(self, number, start_date, cls, i, j):
        return len(self.free_berths(number, start_date, cls, i, j))

    def best_fit(self, number, start_date, cls, i, j, types=None):
        """Free berth whose free run around i..j-1 is shortest (ties: lowest coach, berth).

        ``types`` limits the berth types (e.g. ("LB",) for a senior).
        """
        best = None
        for info in self.free_berths(number, start_date, cls, i, j):
            if types and info["type"] not in types:
                continue
            if best is None or info["gap"] < best["gap"]:
                best = info
        return best

    # changes ---------------------------------------------------------------
    def hold(self, number, start_date, cls, i, j, coach, berth):
        """Sell berth (coach index, berth number) for stops i -> j."""
        st = self.state(number, start_date, cls)
        if not 0 <= i < j <= st.segments:
            raise ValueError(f"bad stretch {i}->{j}")
        bits = st.bits(coach, berth)
        if bits.any_in(i, j - 1):
            raise SeatClash(f"{st.layout.coach_label(coach)}-{berth} already sold on part of {i}->{j}")
        bits.set_range(i, j - 1)
        st.seg.range_add(i, j - 1, 1)
        return st.berth_info(coach, berth)

    def book_best_fit(self, number, start_date, cls, i, j, types=None, tracer=None):
        """Pick a berth by best fit and hold it; None if nothing fits."""
        t = tracer or Tracer()
        st = self.state(number, start_date, cls)
        st.seg.tracer = t
        sold_out = st.seg.query_max(i, j - 1) >= st.capacity
        st.seg.tracer = NULL_TRACER
        if sold_out:
            return None
        info = self.best_fit(number, start_date, cls, i, j, types)
        if info is None:
            return None
        st.seg.tracer = t
        self.hold(number, start_date, cls, i, j, info["coach_index"], info["berth"])
        st.seg.tracer = NULL_TRACER
        return info

    def release(self, number, start_date, cls, i, j, coach, berth):
        """Undo hold(); raises if the berth was not sold for exactly that stretch."""
        st = self.state(number, start_date, cls)
        bits = st.bits(coach, berth)
        if not bits.all_in(i, j - 1):
            raise ValueError(f"{st.layout.coach_label(coach)}-{berth} not sold for {i}->{j}")
        bits.clear_range(i, j - 1)
        st.seg.range_add(i, j - 1, -1)
        return st.berth_info(coach, berth)

    # views -----------------------------------------------------------------
    def coach_view(self, number, start_date, cls, coach, i=None, j=None):
        """Berth grid for one coach: bits per berth, and free-for-stretch flags."""
        st = self.state(number, start_date, cls)
        if not 0 <= coach < st.coaches:
            raise IndexError(f"coach {coach} outside 0..{st.coaches - 1}")
        berths = []
        for b in range(1, st.layout.berths + 1):
            bits = st.bits(coach, b)
            row = {"berth": b, "type": st.layout.type_of(b), "bay": st.layout.bay_of(b),
                   "bits": bits.to_string()}
            if i is not None and j is not None:
                row["free"] = not bits.any_in(i, j - 1)
            berths.append(row)
        return {"train": st.train.number, "class": cls, "coach": st.layout.coach_label(coach),
                "coaches": [st.layout.coach_label(c) for c in range(st.coaches)],
                "segments": st.train.segment_labels(), "berths": berths}

    def inspector(self, number, start_date, cls, tracer=None, operation="query_max",
                  complexity="O(log n)"):
        st = self.state(number, start_date, cls)
        return payload("segment_tree", operation, complexity,
                       st.seg.snapshot(labels=st.train.segment_labels()), tracer,
                       capacity=st.capacity)

    def check_no_double_booking(self, number, start_date, cls):
        """Segment tree counts equal the berth bits, segment by segment."""
        st = self.state(number, start_date, cls)
        counts = [0] * st.segments
        for c in range(st.coaches):
            for b in range(1, st.layout.berths + 1):
                bits = st.bits(c, b)
                for k in range(st.segments):
                    if bits.get(k):
                        counts[k] += 1
        if counts != st.seg.to_list():
            raise AssertionError(f"segment tree {st.seg.to_list()} != bits {counts}")
        st.seg.check_invariants()
        return True

