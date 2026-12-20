from fastapi import APIRouter, Query

from api.state import ok, system

router = APIRouter(prefix="/stations", tags=["stations"])


@router.get("")
def network():
    """All stations and tracks, for the map."""
    c = system.catalog
    return ok({"zones": c.zones, "stations": c.station_list, "tracks": c.tracks})


@router.get("/suggest")
def suggest(q: str = Query(min_length=1, max_length=40), k: int = Query(8, ge=1, le=20)):
    res, insp = system.search.suggest(q, k)
    return ok(res, insp)
