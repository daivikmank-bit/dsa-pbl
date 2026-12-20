import datetime as dt

from fastapi import APIRouter, HTTPException, Query

from api.state import ok, system
from engine.layouts import COACH_PREFIX

router = APIRouter(prefix="/trains", tags=["trains"])


@router.get("/search")
def search(from_: str = Query(alias="from"), to: str = Query(), date: dt.date = Query(),
           sort: str = "departure", after: str | None = None):
    rows, insp = system.search.direct_trains(from_.upper(), to.upper(), date, sort=sort)
    for r in rows:   # fare per passenger for each class (expression tree per class formula)
        t = system.catalog.train(r["train"]["number"])
        for a in r.get("availability", []):
            a["fare"] = system.fare.fare_for_trip(t, a["class"], r["i"], r["j"])["per_passenger"]
    inspectors = [insp]
    first = None
    if after and sort == "departure":
        first, binsp = system.search.first_departure_after(rows, after)
        inspectors.append(binsp)
    if rows:
        r = rows[0]
        inspectors.append(system.inventory.inspector(r["train"]["number"], r["start_date"],
                                                     r["train"]["classes"][0]))
    return ok({"trains": rows, "first_after": first}, inspectors)


@router.get("/{number}")
def train(number: str):
    t = system.catalog.train(number)
    return ok(dict(t.summary(), stops=t.stops, segments=t.segment_labels()),
              {"structure": "linked_list", "operation": "route", "complexity": "O(n)",
               "snapshot": t.route.snapshot(), "steps": [], "counters": {}})


@router.get("/{number}/coach/{coach}")
def coach(number: str, coach: str, date: dt.date, from_: str = Query(alias="from"), to: str = Query()):
    """Berth grid for coach (e.g. S3) on the run that serves `from` on `date`."""
    t = system.catalog.train(number)
    prefix, digits = coach[:1].upper(), coach[1:]
    cls = next((c for c, p in COACH_PREFIX.items() if p == prefix and c in t.classes), None)
    if cls is None or not digits.isdigit():
        raise HTTPException(404, f"train {number} has no coach {coach}")
    stretch = t.stretch(from_.upper(), to.upper())
    if stretch is None:
        raise HTTPException(400, f"train {number} does not run {from_} -> {to}")
    i, j = stretch
    start = t.start_date_for(i, date)
    view = system.inventory.coach_view(number, start, cls, int(digits) - 1, i, j)
    view.update(start_date=start.isoformat(), i=i, j=j, free=system.inventory.exact_free_count(number, start, cls, i, j))
    occ = system.booking.occupants(number, start, cls, int(digits) - 1)
    view["occupants"] = {str(k): v for k, v in occ.items()}
    view["composition"] = [{"coach": f"{COACH_PREFIX[c]}{k + 1}", "class": c}
                           for c in ("1A", "2A", "3A", "SL", "CC") if c in t.classes
                           for k in range(t.classes[c])]
    view["stops"] = [s_["code"] for s_ in t.stops]
    st = system.inventory.state(number, start, cls)
    bit_snaps = [{"berth": b["berth"], "bits": b["bits"]} for b in view["berths"]]
    inspectors = [
        system.inventory.inspector(number, start, cls),
        {"structure": "seat_matrix", "operation": f"row({coach})", "complexity": "O(b)",
         "snapshot": {"type": "grid", "rows": st.coaches, "cols": st.layout.berths,
                      "row_labels": view["coaches"], "focus_row": int(digits) - 1, "bits": bit_snaps},
         "steps": [], "counters": {}},
    ]
    return ok(view, inspectors)


@router.get("/{number}/group-plan")
def group_plan(number: str, date: dt.date, cls: str = Query(alias="class"),
               from_: str = Query(alias="from"), to: str = Query(),
               ages: str = Query(description="comma-separated ages, 2-6 passengers")):
    """Dry run of "seat my family together": where backtracking would seat them. Holds nothing."""
    t = system.catalog.train(number)
    if cls not in t.classes:
        raise HTTPException(404, f"train {number} has no {cls}")
    stretch = t.stretch(from_.upper(), to.upper())
    if stretch is None:
        raise HTTPException(400, f"train {number} does not run {from_} -> {to}")
    try:
        people = [{"age": int(a)} for a in ages.split(",") if a.strip()]
    except ValueError:
        raise HTTPException(400, "ages must be numbers")
    if not 2 <= len(people) <= 6:
        raise HTTPException(400, "a group is 2 to 6 passengers")
    i, j = stretch
    start = t.start_date_for(i, date)
    alloc = system.allocation
    best, tried = alloc.plan_group(number, start, cls, i, j, people)
    st = system.inventory.state(number, start, cls)
    if best is None:
        return ok({"found": False, "tried": tried}, {"structure": "backtracking", "operation": "seat_group",
                   "complexity": "pruned search", "snapshot": {"type": "recursion", "result": "no group placement"},
                   "steps": [], "counters": {}})
    coach, r, tracer = best
    return ok({"found": True, "coach": st.layout.coach_label(coach), "placement": r["placement"],
               "types": r["types"], "scope": r["scope"], "bays": r["bays"], "calls": r["calls"],
               "tried": tried, "seniors": [k for k, p in enumerate(people) if p["age"] >= 60]},
              alloc.group_inspector(st, coach, r, tracer))
