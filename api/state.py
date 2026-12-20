"""One RailFix system shared by every router (in memory; POST /demo/reset rebuilds it)."""

from engine.system import RailFix

system = RailFix(load_bookings=True)


def ok(result, inspector=None):
    """Every response: {"result": ..., "inspector": ...}."""
    return {"result": result, "inspector": inspector}
