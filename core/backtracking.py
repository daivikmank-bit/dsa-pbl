"""Seat a group together by backtracking.

The coach is a list of bays; each bay is a list of (berth_number, berth_type).
``free`` says which berths are free for the whole stretch being booked.

Search order (closest seating first):
  1. one bay (span 1), bays left to right
  2. two neighbouring bays, then three, ... up to the whole coach
For each window of bays, passengers are placed one at a time (seniors and
lower-berth requests first, since they are the hardest to place). A branch is
pruned as soon as a berth is taken or a passenger who needs a lower berth is
offered another type, and the search backs up to try the next berth.

Complexity: in the worst case the search tries every assignment of n
passengers to the c berths in a window, O(c! / (c - n)!); pruning, the
"enough lower berths" check and preference ordering make the real count tiny
(the tracer reports it). Space: O(n) recursion depth.
"""

from core.tracer import tracer_or_null


def seat_group(free, bays, passengers, tracer=None, max_calls=50_000):
    """Place passengers in the closest possible group of free berths.

    free:       callable(berth_number) -> bool, or a list/array indexed by berth number
    bays:       list of bays, each a list of (berth_number, berth_type)
    passengers: list of dicts with optional "need_lower" (bool) and "pref" (berth type)

    Returns {"placement": [berth per passenger], "types": [...], "span": k,
    "bays": [bay indexes], "scope": "same_bay" | "neighbouring_bays" | "same_coach",
    "calls": n} or {"placement": None, "calls": n} if no group seating exists.
    """
    t = tracer_or_null(tracer)
    is_free = free if callable(free) else (lambda b: bool(free[b]))
    n = len(passengers)
    if n == 0:
        return {"placement": [], "types": [], "span": 0, "bays": [], "scope": "same_bay", "calls": 0}

    # hardest passengers first; remember original positions
    order = list(range(n))
    _sort_by_difficulty(order, passengers)

    calls = [0]
    nb = len(bays)
    for span in range(1, nb + 1):
        for start in range(0, nb - span + 1):
            cands = []
            for b in range(start, start + span):
                for berth, btype in bays[b]:
                    if is_free(berth):
                        cands.append((berth, btype))
            if len(cands) < n:
                continue
            lowers = 0
            for _, bt in cands:
                if bt == "LB":
                    lowers += 1
            need = 0
            for p in passengers:
                if p.get("need_lower"):
                    need += 1
            if need > lowers:
                t.step("prune_window", bays=[start, start + span - 1], reason="not enough lower berths")
                continue
            t.step("try_window", bays=[start, start + span - 1], free=len(cands))
            chosen = [None] * n
            used = [False] * len(cands)
            if _place(0, order, passengers, cands, used, chosen, t, calls, max_calls):
                scope = "same_bay" if span == 1 else ("same_coach" if span == nb else "neighbouring_bays")
                return {
                    "placement": [cands[chosen[i]][0] for i in range(n)],
                    "types": [cands[chosen[i]][1] for i in range(n)],
                    "span": span,
                    "bays": list(range(start, start + span)),
                    "scope": scope,
                    "calls": calls[0],
                }
            if calls[0] >= max_calls:
                return {"placement": None, "calls": calls[0], "gave_up": True}
    return {"placement": None, "calls": calls[0]}


def _sort_by_difficulty(order, passengers):
    """Insertion sort: need_lower first, then those with a preference (stable)."""

    def rank(i):
        p = passengers[i]
        return 0 if p.get("need_lower") else (1 if p.get("pref") else 2)

    for i in range(1, len(order)):
        x = order[i]
        j = i - 1
        while j >= 0 and rank(order[j]) > rank(x):
            order[j + 1] = order[j]
            j -= 1
        order[j + 1] = x


def _place(k, order, passengers, cands, used, chosen, t, calls, max_calls):
    calls[0] += 1
    t.count("calls")
    if k == len(order):
        return True
    if calls[0] >= max_calls:
        return False
    pi = order[k]
    p = passengers[pi]
    pref = "LB" if p.get("need_lower") else p.get("pref")
    # two passes: preferred berth type first, then the rest
    for want_pref in (True, False):
        if want_pref and not pref:
            continue
        for ci in range(len(cands)):
            berth, btype = cands[ci]
            if want_pref and btype != pref:
                continue
            if not want_pref and pref and btype == pref:
                continue  # already tried in the first pass
            if used[ci]:
                t.count("clashes")
                continue
            if p.get("need_lower") and btype != "LB":
                t.step("prune", depth=k, passenger=pi, berth=berth, reason="needs lower berth")
                t.count("pruned")
                continue
            used[ci] = True
            chosen[pi] = ci
            t.step("choose", depth=k, passenger=pi, berth=berth, type=btype)
            if _place(k + 1, order, passengers, cands, used, chosen, t, calls, max_calls):
                return True
            used[ci] = False
            chosen[pi] = None
            t.step("backtrack", depth=k, passenger=pi, berth=berth)
            t.count("backtracks")
    return False
