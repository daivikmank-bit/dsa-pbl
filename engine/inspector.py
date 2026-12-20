"""Build the `inspector` field that every API response carries."""


def payload(structure, operation, complexity, snapshot, tracer=None, **extra):
    out = {
        "structure": structure,
        "operation": operation,
        "complexity": complexity,
        "snapshot": snapshot,
        "steps": [],
        "counters": {},
    }
    if tracer is not None:
        drained = tracer.drain()
        out["steps"] = drained["steps"]
        out["counters"] = drained["counters"]
        if drained["truncated"]:
            out["truncated"] = True
    out.update(extra)
    return out
