"""The complexity table and the latest scripts/bench.py results (for the Complexity screen)."""

import json

from fastapi import APIRouter

from api.state import ok
from engine.complexity import rows
from engine.system import DATA_DIR

router = APIRouter(tags=["bench"])


@router.get("/bench")
def bench():
    """Complexity table plus data/bench_results.json (null until bench.py has been run)."""
    path = DATA_DIR / "bench_results.json"
    results = json.loads(path.read_text()) if path.exists() else None
    return ok({"complexity": rows(), "bench": results})
