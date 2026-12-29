"""RailFix API.  Run:  .venv/bin/uvicorn api.main:app --reload   (docs at /docs)"""

import asyncio

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routers import (admin, bench, booking, database, demo, edge_cases, pnr, routes, stations, story, tatkal,
                         trains)
from core.expression_tree import FormulaError
from engine.booking import BookingError
from engine.inventory import SeatClash

app = FastAPI(title="RailFix", description="IRCTC-style booking on hand-written data structures")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"],
                   allow_headers=["*"])

for r in (stations, trains, routes, booking, pnr, tatkal, admin, demo, bench, edge_cases, story, database):
    app.include_router(r.router)

# The RailFix system is one in-memory object shared by every request, and its structures
# are not thread-safe (even GETs can expire holds). FastAPI runs sync endpoints on a thread
# pool, so requests are served one at a time: a story or edge-case replay, which wipes and
# rebuilds a train run, can never interleave with a booking.
_system_lock = asyncio.Lock()


@app.middleware("http")
async def one_request_at_a_time(request: Request, call_next):
    async with _system_lock:
        return await call_next(request)


def _error(status, exc):
    msg = exc.args[0] if exc.args else str(exc)
    return JSONResponse(status_code=status, content={"detail": str(msg)})


@app.exception_handler(KeyError)
async def not_found(_: Request, exc: KeyError):
    return _error(404, exc)


@app.exception_handler(BookingError)
async def bad_booking(_: Request, exc: BookingError):
    return _error(400, exc)


@app.exception_handler(SeatClash)
async def clash(_: Request, exc: SeatClash):
    return _error(409, exc)


@app.exception_handler(ValueError)
async def bad_value(_: Request, exc: ValueError):
    return _error(400, exc)


@app.exception_handler(FormulaError)
async def bad_formula(_: Request, exc: FormulaError):
    return _error(500, exc)


@app.get("/health")
def health():
    return {"ok": True}
