from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from api.state import ok, system

router = APIRouter(prefix="/tatkal", tags=["tatkal"])


class SimRequest(BaseModel):
    users: int = Field(10_000, ge=1, le=50_000)
    bots: int = Field(200, ge=0, le=2_000)
    seats: int = Field(400, ge=1, le=5_000)
    mode: Literal["fair", "race"] = "fair"
    seed: int = 42
    server_rps: int = Field(50, ge=10, le=10_000)


@router.post("/simulate")
def simulate(body: SimRequest):
    result, inspectors = system.tatkal.simulate(**body.model_dump())
    return ok(result, inspectors)


@router.get("/{run_id}/frames")
def frames(run_id: str, from_: int = Query(0, alias="from", ge=0), to: int | None = Query(None, ge=0)):
    return ok(system.tatkal.frames(run_id, from_, to))
