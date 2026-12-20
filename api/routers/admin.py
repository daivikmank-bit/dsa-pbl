import datetime as dt
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from api.state import ok, system

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/bookings")
def bookings(from_: dt.date = Query(alias="from"), to: dt.date = Query()):
    res, insp = system.admin.bookings(from_, to)
    return ok(res, insp)


@router.get("/revenue")
def revenue(from_: dt.date = Query(alias="from"), to: dt.date = Query()):
    res, insp = system.admin.revenue(from_, to)
    return ok(res, insp)


@router.get("/platforms/{station}")
def platforms(station: str):
    res, insp = system.admin.platform_timeline(station.upper())
    return ok(res, insp)


class Assign(BaseModel):
    platform: int = Field(ge=1)
    train: str = Field(min_length=1, max_length=10)
    start: str = Field(pattern=r"^\d{2}:\d{2}$")
    end: str = Field(pattern=r"^\d{2}:\d{2}$")


@router.post("/platforms/{station}/assign")
def assign(station: str, body: Assign):
    res, insp = system.admin.assign_platform(station.upper(), body.platform, body.train, body.start, body.end)
    return ok(res, insp)


@router.get("/zones")
def zones(focus: str | None = None):
    res, insp = system.admin.zone_tree(focus.upper() if focus else None)
    return ok(res, insp)


class Block(BaseModel):
    a: str
    b: str


@router.get("/network")
def network():
    res, insp = system.admin.network_state()
    return ok(res, insp)


@router.post("/block-track")
def block(body: Block):
    res, insp = system.admin.block_track(body.a.upper(), body.b.upper())
    return ok(res, insp)


class NewTrain(BaseModel):
    number: str = Field(pattern=r"^\d{5}$")
    name: str = Field(min_length=1, max_length=40)
    type: Literal["Rajdhani", "Shatabdi", "Superfast", "Express", "Mail"] = "Express"
    route: list[str] = Field(min_length=2, max_length=20)
    departs: str = Field(pattern=r"^\d{2}:\d{2}$")


@router.get("/trains")
def train_index():
    res, insp = system.admin.train_index()
    return ok(res, insp)


@router.post("/trains")
def add_train(body: NewTrain):
    res, insp = system.admin.add_train(body.number, body.name, body.type, body.route, body.departs)
    return ok(res, insp)


@router.get("/trees/compare")
def compare(n: int = Query(1000, ge=1, le=2000)):
    return ok(system.admin.compare_trees(n))


@router.post("/undo")
def undo():
    res, insp = system.admin.undo()
    return ok(res, insp)


@router.get("/history")
def history():
    return ok(system.admin.history())
