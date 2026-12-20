import datetime as dt
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from api.state import ok, system

router = APIRouter(prefix="/booking", tags=["booking"])


class Passenger(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    age: int = Field(ge=1, le=120)
    gender: Literal["M", "F", "O"] = "O"
    pref: Literal["LB", "MB", "UB", "SL", "SU", "W", "M", "A"] | None = None


class TrainStep(BaseModel):
    train: str
    from_: str = Field(alias="from")
    to: str
    date: dt.date
    class_: str = Field(alias="class")


class PassengersStep(BaseModel):
    passengers: list[Passenger] = Field(min_length=1, max_length=6)
    quota: Literal["GN", "SS", "LD"] = "GN"
    tatkal: bool = False
    together: bool = False
    berths: list[str] | None = Field(None, max_length=6)  # e.g. ["S3-12"], picked on the coach screen


class Step(BaseModel):
    kind: Literal["train", "passengers", "review"]
    data: dict = {}


class QuickBooking(TrainStep, PassengersStep):
    pass


@router.post("/start")
def start():
    state, insp = system.booking.start_session()
    return ok(state, insp)


@router.get("/{sid}")
def session(sid: str):
    state, insp = system.booking.session(sid)
    return ok(state, insp)


@router.post("/{sid}/step")
def step(sid: str, body: Step):
    data = body.data
    if body.kind == "train":
        t = TrainStep(**data)
        data = {"train": t.train, "from": t.from_.upper(), "to": t.to.upper(),
                "date": t.date.isoformat(), "class": t.class_}
    elif body.kind == "passengers":
        p = PassengersStep(**data)
        data = {"passengers": [x.model_dump() for x in p.passengers], "quota": p.quota,
                "tatkal": p.tatkal, "together": p.together, "berths": p.berths}
    state, insp = system.booking.push_step(sid, body.kind, data)
    return ok(state, insp)


@router.post("/{sid}/back")
def back(sid: str):
    state, insp = system.booking.back(sid)
    return ok(state, insp)


@router.get("/{sid}/fare")
def fare(sid: str):
    f, insp = system.booking.session_fare(sid)
    return ok(f, insp)


@router.post("/{sid}/confirm")
def confirm(sid: str):
    booking, inspectors = system.booking.confirm(sid)
    return ok(booking, inspectors)


@router.post("")
def quick_book(body: QuickBooking):
    """Book in one call (scripts, tests, demo set-up)."""
    booking, inspectors = system.booking.book(
        body.train, body.date, body.from_.upper(), body.to.upper(), body.class_,
        [p.model_dump() for p in body.passengers], quota=body.quota, tatkal=body.tatkal,
        together=body.together, berths=body.berths)
    return ok(booking, inspectors)
