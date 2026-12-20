"""Edge cases: a simple system's failure next to RailFix's fix, run on the live data."""

from fastapi import APIRouter

from api.state import ok, system
from engine.edge_cases import EdgeCaseService

router = APIRouter(prefix="/edge-cases", tags=["edge cases"])


@router.get("")
def list_cases():
    return ok(EdgeCaseService(system).list())


@router.post("/{case_id}/run")
def run_case(case_id: str):
    """Set up the situation on its own train run (wiping that run first) and compare."""
    result, inspector = EdgeCaseService(system).run(case_id)
    return ok(result, inspector)
