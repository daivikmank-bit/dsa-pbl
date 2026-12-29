"""The database behind the structures: status, event log, waitlist rows, consistency."""

from fastapi import APIRouter, HTTPException

from api.state import ok, system
from engine.catalog import parse_date

router = APIRouter(prefix="/db", tags=["database"])


def _store():
    if system.store is None:
        raise HTTPException(status_code=404, detail="the API is running without a database (RAILFIX_DB=off)")
    return system.store


@router.get("/status")
def status():
    s = _store()
    return ok(dict(s.stats(), loaded_from=system.source, load_seconds=round(system.load_seconds, 3),
                   bookings_in_memory=len(system.booking.pnrs), last_sql=s.last_sql))


@router.get("/events")
def events(limit: int = 40, after: int = 0):
    return ok({"events": _store().events(min(max(limit, 1), 500), after)})


@router.get("/waitlist")
def waitlist(train: str = "20601", start_date: str = "2027-01-15", cls: str = "2A"):
    """The same run's RAC and waitlist twice: from the structures, and from the tables."""
    s = _store()
    start = parse_date(start_date).isoformat()
    view = system.booking.waitlist.view(train, start, cls)
    memory = [dict(e, list="RAC", position=k) for k, e in enumerate(view["rac"], 1)] + \
             [dict(e, list="WL", position=k) for k, e in enumerate(view["waitlist"], 1)]
    return ok({"train": train, "start_date": start, "class": cls, "rac_limit": view["rac_limit"],
               "memory": memory, "database": s.waiting(train, start, cls)},
              system.booking.waitlist.inspector(train, start, cls, operation="waitlist"))


@router.get("/consistency")
def consistency():
    """Compare every booking in the structures with its rows in the database.

    Equal records mean a restart would rebuild exactly the state in memory now,
    including RAC / waitlist order (each waiting passenger's saved seq).
    """
    s = _store()
    memory = {r["pnr"]: r for r in system.booking.export()}
    disk = {r["pnr"]: r for r in s.load()}
    mismatched = [p for p in memory if p in disk and memory[p] != disk[p]]
    only_memory = [p for p in memory if p not in disk]
    only_disk = [p for p in disk if p not in memory]
    waiting = sum(1 for r in disk.values() for p in r["passengers"] if p["status"] in ("RAC", "WL"))
    return ok({"bookings_in_memory": len(memory), "bookings_in_database": len(disk),
               "waiting_passengers": waiting,
               "mismatched": mismatched[:20], "only_in_memory": only_memory[:20], "only_in_database": only_disk[:20],
               "consistent": not (mismatched or only_memory or only_disk)})
