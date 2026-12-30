"""Seat a group together by backtracking. C code: core/c/backtracking.c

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

import ctypes

from core._lib import lib, on
from core.tracer import tracer_or_null


def _longs(values):
    return (ctypes.c_long * len(values))(*values)


def seat_group(free, bays, passengers, tracer=None, max_calls=50_000):
    """Place passengers in the closest possible group of free berths.

    free:       callable(berth_number) -> bool, or a list/array indexed by berth number
    bays:       list of bays, each a list of (berth_number, berth_type)
    passengers: list of dicts with optional "need_lower" (bool) and "pref" (berth type)

    Returns {"placement": [berth per passenger], "types": [...], "span": k,
    "bays": [bay indexes], "scope": "same_bay" | "neighbouring_bays" | "same_coach",
    "calls": n} or {"placement": None, "calls": n} if no group seating exists.
    """
    n, nb = len(passengers), len(bays)
    if n == 0:
        return {"placement": [], "types": [], "span": 0, "bays": [], "scope": "same_bay", "calls": 0}

    # the coach as flat lists, with each bay's start position
    berths, types, starts = [], [], [0]
    for bay in bays:
        for berth, btype in bay:
            berths.append(berth)
            types.append(btype)
        starts.append(len(berths))
    need = [1 if p.get("need_lower") else 0 for p in passengers]
    prefs = ["LB" if p.get("need_lower") else p.get("pref") for p in passengers]

    is_free = [bool(free(b) if callable(free) else free[b]) for b in berths]
    placed, info = [], _longs([0, 0, 0])
    result = lib.seat_search(is_free, berths, types, _longs(starts), nb,
                             _longs(need), prefs, n, max_calls, placed, info, on(tracer_or_null(tracer)))
    span, start, calls = info
    if result == 1:
        return {
            "placement": [b for b, _ in placed],
            "types": [t for _, t in placed],
            "span": span,
            "bays": list(range(start, start + span)),
            "scope": "same_bay" if span == 1 else ("same_coach" if span == nb else "neighbouring_bays"),
            "calls": calls,
        }
    if result == 2:
        return {"placement": None, "calls": calls, "gave_up": True}
    return {"placement": None, "calls": calls}
