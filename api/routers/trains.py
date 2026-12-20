import datetime as dt

from fastapi import APIRouter, HTTPException, Query

from api.state import ok, system
from engine.layouts import COACH_PREFIX

router = APIRouter(prefix="/trains", tags=["trains"])


@router.get("/search")
def search(from_: str = Query(alias="from"), to: str = Query(), date: dt.date = Query(),
           sort: str = "departure", after: str | None = None):
    rows, insp = system.search.direct_trains(from_.upper(), to.upper(), date, sort=sort)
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
