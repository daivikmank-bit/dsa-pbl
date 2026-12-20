from typing import Literal

from fastapi import APIRouter, Query

from api.state import ok, system

router = APIRouter(prefix="/routes", tags=["routes"])


@router.get("")
def routes(from_: str = Query(alias="from"), to: str = Query(),
           mode: Literal["fastest", "cheapest", "fewest_changes"] = "fastest"):
    route, insp = system.search.connecting_routes(from_.upper(), to.upper(), mode)
    return ok(route, insp)
