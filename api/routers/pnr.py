import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel

from api.state import ok, system

router = APIRouter(tags=["pnr"])


class CancelBody(BaseModel):
    passengers: list[int] | None = None  # 1-based; all if omitted


@router.get("/pnr/{pnr}")
def status(pnr: str):
    view, insp = system.booking.status(pnr)
    return ok(view, insp)


@router.get("/pnr/{pnr}/messages")
def messages(pnr: str):
    res, insp = system.booking.inbox(pnr)
    return ok(res, insp)


@router.post("/pnr/{pnr}/cancel")
def cancel(pnr: str, body: CancelBody | None = None):
    res, inspectors = system.booking.cancel(pnr, body.passengers if body else None)
    return ok(res, inspectors)


@router.get("/waitlist/{train}/{start_date}/{cls}")
def waitlist(train: str, start_date: dt.date, cls: str):
    """RAC and waitlist for the run that left its origin on start_date."""
    system.catalog.train(train)
    view = system.waitlist.view(train, start_date, cls)
    return ok(view, system.waitlist.inspector(train, start_date, cls, operation="view"))
