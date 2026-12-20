"""AllocationService: pick actual berths for the passengers of one booking.

Rules
* A group (2–6 passengers, together=True) is seated by backtracking, coach by
  coach; the coach giving the tightest placement (fewest bays) wins.
* Otherwise passengers are seated one by one:
  - seniors (60+) and anyone asking for a lower berth take lower berths from a
    MinHeap keyed by (free-gap, coach, berth): best fit first, then berth number
  - others take a berth of their preferred type if one fits, else the best fit
* Anyone who cannot be seated gets None; BookingService puts them on RAC/WL.
"""

from core.backtracking import seat_group
from core.binary_heap import MinHeap
from core.tracer import Tracer
from engine.inspector import payload

SENIOR_AGE = 60
GROUP_MIN, GROUP_MAX = 2, 6


def needs_lower(p):
    return p.get("age", 0) >= SENIOR_AGE or p.get("pref") == "LB"


class AllocationService:
    def __init__(self, inventory):
        self.inventory = inventory

    def allocate(self, number, start_date, cls, i, j, passengers, together=False, chosen=None):
        """Hold berths; returns (list of berth info or None per passenger, inspector list).

        ``chosen``: optional (coach index, berth) per passenger, picked on the
        coach screen. All must be free for the stretch, or nothing is held.
        """
        inspectors = []
        if chosen:
            return self._chosen(number, start_date, cls, i, j, passengers, chosen), inspectors
        if together and GROUP_MIN <= len(passengers) <= GROUP_MAX:
            placed, insp = self._group(number, start_date, cls, i, j, passengers)
            inspectors.append(insp)
            if placed is not None:
                return placed, inspectors
        placed, insp = self._individual(number, start_date, cls, i, j, passengers)
        if insp:
            inspectors.append(insp)
        return placed, inspectors

    def _chosen(self, number, start_date, cls, i, j, passengers, chosen):
        from engine.inventory import SeatClash
        st = self.inventory.state(number, start_date, cls)
        if len(chosen) != len(passengers):
            raise SeatClash("pick one berth per passenger")
        for k, (coach, berth) in enumerate(chosen):
            if not (0 <= coach < st.coaches and 1 <= berth <= st.layout.berths):
                raise SeatClash(f"no berth {st.layout.coach_label(coach)}-{berth} in {cls}")
            if chosen.index((coach, berth)) != k:
                raise SeatClash("the same berth was picked twice")
            if st.bits(coach, berth).any_in(i, j - 1):
                raise SeatClash(f"{st.layout.coach_label(coach)}-{berth} was just taken for part of your trip")
        return [self.inventory.hold(number, start_date, cls, i, j, c, b) for c, b in chosen]

    # group -----------------------------------------------------------------
    def plan_group(self, number, start_date, cls, i, j, passengers):
        """Dry run of group seating: the best placement and its search trace. Holds nothing.

        Returns (best or None, tried) where best = (coach, result, tracer) and tried
        lists every coach searched with its outcome.
        """
        st = self.inventory.state(number, start_date, cls)
        people = [{"need_lower": needs_lower(p), "pref": p.get("pref")} for p in passengers]
        best, tried = None, []
        for coach in range(st.coaches):
            t = Tracer(max_steps=400)

            def free(berth, c=coach):
                return not st.bits(c, berth).any_in(i, j - 1)

            r = seat_group(free, st.layout.bays, people, tracer=t)
            tried.append({"coach": st.layout.coach_label(coach), "placement": r["placement"],
                          "span": r.get("span"), "calls": r["calls"]})
            if r["placement"] is not None and (best is None or r["span"] < best[1]["span"]):
                best = (coach, r, t)
                if r["span"] == 1:
                    break
        return best, tried

    def group_inspector(self, st, coach, r, t):
        snap = {"type": "recursion", "coach": st.layout.coach_label(coach), "scope": r["scope"],
                "bays": r["bays"], "placement": r["placement"], "calls": r["calls"]}
        return payload("backtracking", "seat_group", "pruned search", snap, t)

    def _group(self, number, start_date, cls, i, j, passengers):
        best, _ = self.plan_group(number, start_date, cls, i, j, passengers)
        st = self.inventory.state(number, start_date, cls)
        if best is None:
            return None, payload("backtracking", "seat_group", "pruned search",
                                 {"type": "recursion", "result": "no group placement"})
        coach, r, t = best
        placed = [self.inventory.hold(number, start_date, cls, i, j, coach, b) for b in r["placement"]]
        return placed, self.group_inspector(st, coach, r, t)

    # one by one ------------------------------------------------------------
    def _individual(self, number, start_date, cls, i, j, passengers):
        placed = [None] * len(passengers)
        free = self.inventory.free_berths(number, start_date, cls, i, j)
        taken = [False] * len(free)
        # lower berths for seniors, best fit first
        t = Tracer()
        heap = MinHeap(key=lambda k: (free[k]["gap"], free[k]["coach_index"], free[k]["berth"]),
                       label=lambda k: f"{free[k]['coach']}-{free[k]['berth']}", tracer=t)
        lowers = [k for k in range(len(free)) if free[k]["type"] == "LB"]
        heap.heapify(lowers)
        heap_snapshot = heap.snapshot()
        used_heap = False
        order = [k for k in range(len(passengers)) if needs_lower(passengers[k])] + \
                [k for k in range(len(passengers)) if not needs_lower(passengers[k])]
        for pi in order:
            p = passengers[pi]
            choice = None
            if needs_lower(p):
                while not heap.is_empty():
                    k = heap.pop()
                    used_heap = True
                    if not taken[k]:
                        choice = k
                        break
            if choice is None:
                choice = _best_fit(free, taken, p.get("pref"))
            if choice is None:
                continue
            taken[choice] = True
            f = free[choice]
            placed[pi] = self.inventory.hold(number, start_date, cls, i, j, f["coach_index"], f["berth"])
        insp = None
        if used_heap:
            insp = payload("min_heap", "pop lower berths for seniors", "O(log n) per pop",
                           heap_snapshot, t)
        return placed, insp


def _best_fit(free, taken, pref):
    best = None
    for want in ((pref,) if pref else ()) + (None,):
        for k in range(len(free)):
            if taken[k] or (want and free[k]["type"] != want):
                continue
            if best is None or free[k]["gap"] < free[best]["gap"]:
                best = k
        if best is not None:
            return best
    return None
