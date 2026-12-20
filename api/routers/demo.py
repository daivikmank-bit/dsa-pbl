import time

from fastapi import APIRouter

from api.state import ok, system

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/reset")
def reset():
    t0 = time.perf_counter()
    system.reset()
    return ok({"reset": True, "seconds": round(time.perf_counter() - t0, 3)})
