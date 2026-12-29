import time

from fastapi import APIRouter

from api.state import ok, system

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/reset")
def reset(bookings: bool = True):
    """Rebuild everything from data/; with bookings=false the trains start empty."""
    t0 = time.perf_counter()
    system.reset(load_bookings=bookings)
    return ok({"reset": True, "seeded_bookings": system.seeded, "database": system.store is not None,
               "seconds": round(time.perf_counter() - t0, 3)})


@router.get("/scenarios")
def scenarios():
    return ok(system.scenarios)
